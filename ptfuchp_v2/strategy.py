import io
import os
from logging import INFO
from pathlib import Path
from typing import Callable, Dict, Iterable, Optional

import torch
import wandb
from flwr.app import ArrayRecord, ConfigRecord, Message, MetricRecord
from flwr.common import log, logger
from flwr.serverapp import Grid
from flwr.serverapp.strategy import FedAvg, Result
from flwr.serverapp.strategy.strategy_utils import log_strategy_start_info
from fast_pytorch_kmeans import KMeans

from .task import CHECKPOINT_DIR, load_checkpoint_if_exists, is_checkpoint_better, save_checkpoint

# todo:Saving checkpoint...的时候，这个metrics是否是当前的partition的，需要验证一下
PROJECT_NAME = "ptfuchp"
SERVER_CHECKPOINT_DIR = os.path.join(CHECKPOINT_DIR, "server")


class PTFUCH_FedAvgStrategy(FedAvg):
    def __init__(self, num_clusters: int = 24, **kwargs):
        super().__init__(**kwargs)
        self.global_prototypes = None
        self.num_clusters = num_clusters
        self.best_metrics = {"mAP_i2t": 0.0, "mAP_t2i": 0.0}
        self._last_aggregated_metrics = None  # Track last round's metrics
        self._current_round = 0  # Track current round

        # Load best metrics and prototypes if checkpoint exists
        checkpoint = load_checkpoint_if_exists(SERVER_CHECKPOINT_DIR, device=None, checkpoint_type="best")
        if checkpoint["exists"]:
            self.best_metrics = checkpoint["metrics"]
            self.global_prototypes = checkpoint.get("prototypes")
            print(f"✓ Server: Loaded best metrics from checkpoint")
            print(f"  Best metrics - I→T: {self.best_metrics['mAP_i2t']:.4f}, "
                  f"T→I: {self.best_metrics['mAP_t2i']:.4f}")
            if self.global_prototypes is not None:
                print(f"  Global prototypes shape: {self.global_prototypes.shape}")

    def aggregate_train(
        self,
        server_round: int,
        replies: Iterable[Message],
    ) -> tuple[ArrayRecord | None, MetricRecord | None]:
        """Aggregate training results, compute global prototypes, and save checkpoint if metrics improved."""

        # Track current round
        self._current_round = server_round

        # normal progress of FedAvg
        array, metrics = super().aggregate_train(server_round, replies)

        # Save checkpoint if previous round's metrics were better
        # (we check here because we have the aggregated arrays)
        if self._last_aggregated_metrics is not None:
            if is_checkpoint_better(self._last_aggregated_metrics, self.best_metrics):
                print(f"\n{'='*60}")
                print(f"Server: Metrics improved! Saving checkpoint...")
                print(f"  Previous: I→T={self._last_aggregated_metrics['mAP_i2t']:.4f}, "
                      f"T→I={self._last_aggregated_metrics['mAP_t2i']:.4f}")
                print(f"  Best: I→T={self.best_metrics['mAP_i2t']:.4f}, "
                      f"T→I={self.best_metrics['mAP_t2i']:.4f}")
                print(f"{'='*60}\n")

                save_checkpoint(
                    arrays=array,
                    prototypes=torch.tensor(self.global_prototypes) if self.global_prototypes is not None else None,
                    metrics=self._last_aggregated_metrics,
                    checkpoint_dir=SERVER_CHECKPOINT_DIR,
                    round_num=server_round - 1,  # Previous round's metrics
                    checkpoint_type="best"
                )

                self.best_metrics = self._last_aggregated_metrics

        clients_prototypes = []
        print("strategy: aggregate the prototypes from all clients selected...")
        for reply in replies:
            # prototypes are not semantically "metrics", i put here just for convenient
            local_prototypes = reply.content["metrics"]["local_prototypes"]
            print("type of local_prototypes: ", type(local_prototypes))
            print("length of local_prototypes (flattened list): ", len(local_prototypes))

            # the client flatten prototypes to send it, so we need reshape it here
            local_prototypes = torch.tensor(local_prototypes).reshape(self.num_clusters, -1)
            print("shape of local_prototypes after reshape: ", local_prototypes.shape)
            clients_prototypes.append(local_prototypes)

        print("strategy: the shape of prototypes of all clients: ", clients_prototypes.__sizeof__())
        # Concatenate all client prototypes along dim 0
        # Each client contributes (num_clusters, bit) prototypes
        # Result: (num_clients * num_clusters, bit) - 2D tensor for K-means
        X = torch.cat(clients_prototypes, dim=0)

        clustering_model = KMeans(n_clusters=self.num_clusters)
        clustering_model.fit(X)
        # todo: 如果phase2对于全局原型的使用出现错误，可能就来自于这里的类型问题
        print("shape of global_prototypes: ", clustering_model.centroids.numpy().shape)
        self.global_prototypes = clustering_model.centroids.numpy()

        return array, metrics

    def aggregate_evaluate(
        self,
        server_round: int,
        replies: Iterable[Message],
    ) -> MetricRecord | None:
        """Aggregate evaluation metrics and save checkpoint if improved."""

        # Aggregate client evaluation metrics (weighted by num-examples)
        total_examples = 0
        weighted_i2t = 0.0
        weighted_t2i = 0.0
        total_avg = 0.0

        # Track per-client metrics for wandb logging
        per_client_metrics = {}

        for reply in replies:
            metrics = reply.content["metrics"]
            num_examples = metrics.get("num-examples", 1)

            i2t = metrics.get("mAP_i2t", 0.0)
            t2i = metrics.get("mAP_t2i", 0.0)
            avg = metrics.get("avg_map", (i2t + t2i) / 2.0)

            weighted_i2t += i2t * num_examples
            weighted_t2i += t2i * num_examples
            total_avg += avg * num_examples
            total_examples += num_examples

            # Store per-client metrics using partition_id (fixed 0-9)
            partition_id = metrics.get("partition_id", reply.metadata.src_node_id)
            per_client_metrics[f"client_{partition_id}/mAP_i2t"] = i2t
            per_client_metrics[f"client_{partition_id}/mAP_t2i"] = t2i
            per_client_metrics[f"client_{partition_id}/avg_map"] = avg

        if total_examples == 0:
            return None

        aggregated_metrics = {
            "mAP_i2t": weighted_i2t / total_examples,
            "mAP_t2i": weighted_t2i / total_examples,
            "avg_map": total_avg / total_examples,
        }

        print(f"\n{'='*60}")
        print(f"Round {server_round} - Aggregated Evaluation Metrics:")
        print(f"  I→T: {aggregated_metrics['mAP_i2t']:.4f}")
        print(f"  T→I: {aggregated_metrics['mAP_t2i']:.4f}")
        print(f"  Avg: {aggregated_metrics['avg_map']:.4f}")
        print(f"  Best: I→T={self.best_metrics['mAP_i2t']:.4f}, "
              f"T→I={self.best_metrics['mAP_t2i']:.4f}")
        print(f"{'='*60}\n")

        # Log metrics to wandb (both aggregated and per-client)
        log_data = {
            "round": server_round,
            "mAP_i2t": aggregated_metrics['mAP_i2t'],
            "mAP_t2i": aggregated_metrics['mAP_t2i'],
            "avg_map": aggregated_metrics['avg_map'],
            "best_mAP_i2t": self.best_metrics['mAP_i2t'],
            "best_mAP_t2i": self.best_metrics['mAP_t2i'],
            "num_clients": len(replies),
        }
        log_data.update(per_client_metrics)  # Add per-client metrics
        wandb.log(log_data)

        # Save checkpoint if metrics improved (using arrays from previous aggregation)
        # Note: We'll save at the end of aggregate_train since we have arrays there
        self._last_aggregated_metrics = aggregated_metrics

        # Return aggregated metrics (FedAvg base class will handle logging)
        return MetricRecord(aggregated_metrics)

    def configure_train(
        self, server_round: int, arrays: ArrayRecord, config: ConfigRecord, grid: Grid
    ) -> Iterable[Message]:
        # Pass current round to clients
        config["current-round"] = server_round

        # Add prototypes to config if they exist (server round 2+)
        if self.global_prototypes is not None:
            # ConfigRecord doesn't support 2D lists, must flatten to 1D
            # Client will reshape back using num_clusters from config
            config["global_prototypes"] = self.global_prototypes.flatten().tolist()

        return super().configure_train(server_round, arrays, config, grid)

