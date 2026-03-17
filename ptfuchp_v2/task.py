import math
import os
from datetime import datetime
from typing import Dict, Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from datasets import Dataset as HF_dataset  # set this name to avoid conflict with torch Dataset
from fast_pytorch_kmeans import KMeans
from flwr_datasets.partitioner import DirichletPartitioner
from torch.nn.utils.clip_grad import clip_grad_norm_
from torch.utils.data import DataLoader

PARTITION_DIR = "./data/partitions"  # Directory for pre-computed partition files
CHECKPOINT_DIR = "./checkpoints"  # Directory for model checkpoints


def load_checkpoint_if_exists(checkpoint_dir: str, device: torch.device | None = None, checkpoint_type: str = "best") -> Dict[str, Any]:
    """Load checkpoint if it exists.

    Args:
        checkpoint_dir: Directory containing checkpoint files
        device: Device to load models onto (None for server-side, loads to CPU)
        checkpoint_type: "best" or "current"

    Returns:
        Dictionary with:
        - "exists": bool
        - "models": state_dict or ArrayRecord (if exists)
        - "prototypes": tensor (if exists)
        - "metrics": dict with mAP_i2t, mAP_t2i (if exists)
    """
    models_pt_path = os.path.join(checkpoint_dir, f"models_{checkpoint_type}.pt")
    prototypes_path = os.path.join(checkpoint_dir, f"prototypes_{checkpoint_type}.pt")
    metrics_path = os.path.join(checkpoint_dir, "metrics_best.txt")

    if not os.path.exists(models_pt_path):
        return {"exists": False}

    # Load models (state_dict for client, ArrayRecord for server)
    map_device = device if device is not None else "cpu"
    state_dict = torch.load(models_pt_path, map_location=map_device, weights_only=False)

    # Load prototypes
    prototypes = torch.load(prototypes_path, map_location=map_device, weights_only=False)

    # Load metrics
    metrics = {}
    if os.path.exists(metrics_path):
        with open(metrics_path, "r") as f:
            for line in f:
                if line.startswith("best_i2t:"):
                    metrics["mAP_i2t"] = float(line.split(":")[1].strip())
                elif line.startswith("best_t2i:"):
                    metrics["mAP_t2i"] = float(line.split(":")[1].strip())

    print(f"✓ Loaded {checkpoint_type} checkpoint from {checkpoint_dir}")

    return {
        "exists": True,
        "models": state_dict,
        "prototypes": prototypes,
        "metrics": metrics
    }


def is_checkpoint_better(current_metrics: Dict[str, float], best_metrics: Dict[str, float]) -> bool:
    """Check if current metrics are better than best (in-memory comparison).

    Args:
        current_metrics: Current metrics {"mAP_i2t": 0.685, "mAP_t2i": 0.615}
        best_metrics: Best metrics {"mAP_i2t": 0.650, "mAP_t2i": 0.600}

    Returns:
        True if neither degrades and at least one improves
    """
    current_i2t = current_metrics.get("mAP_i2t", 0)
    current_t2i = current_metrics.get("mAP_t2i", 0)
    best_i2t = best_metrics.get("mAP_i2t", 0)
    best_t2i = best_metrics.get("mAP_t2i", 0)

    if current_i2t >= best_i2t and current_t2i >= best_t2i:
        if current_i2t > best_i2t or current_t2i > best_t2i:
            return True

    return False


def save_checkpoint(
    models: Dict[str, nn.Module] | None = None,
    prototypes: torch.Tensor | None = None,
    metrics: Dict[str, float] | None = None,
    checkpoint_dir: str = CHECKPOINT_DIR,
    round_num: int = 0,
    checkpoint_type: str = "best",
    arrays = None,  # ArrayRecord for server-side checkpoint
):
    """Save checkpoint to disk.

    Args:
        models: Dictionary of model names to model objects (for client-side)
        prototypes: Prototype tensor [num_clusters, bit]
        metrics: Dictionary of metric names to values
        checkpoint_dir: Directory path
        round_num: Current round number
        checkpoint_type: "best" or "current"
        arrays: ArrayRecord object (for server-side checkpoint, takes precedence over models)
    """
    os.makedirs(checkpoint_dir, exist_ok=True)

    # Save models
    models_path = os.path.join(checkpoint_dir, f"models_{checkpoint_type}.pt")
    if arrays is not None:
        # Server-side: save ArrayRecord directly
        torch.save(arrays, models_path)
    else:
        # Client-side: convert model objects to state_dict
        state_dict = {}
        for name, model in models.items():
            state_dict.update({f"{name}.{k}": v for k, v in model.state_dict().items()})
        torch.save(state_dict, models_path)

    # Save prototypes
    prototypes_path = os.path.join(checkpoint_dir, f"prototypes_{checkpoint_type}.pt")
    torch.save(prototypes, prototypes_path)

    # Update metrics_best.txt (only for "best" checkpoints)
    if checkpoint_type == "best":
        best_path = os.path.join(checkpoint_dir, "metrics_best.txt")
        timestamp = datetime.now().strftime("%Y-%m-%d_%H:%M:%S")
        avg_map = (metrics.get("mAP_i2t", 0) + metrics.get("mAP_t2i", 0)) / 2
        with open(best_path, "w") as f:
            f.write(f"best_i2t: {metrics.get('mAP_i2t', 0):.4f}\n")
            f.write(f"best_t2i: {metrics.get('mAP_t2i', 0):.4f}\n")
            f.write(f"best_avg: {avg_map:.4f}\n")
            f.write(f"round: {round_num}\n")
            f.write(f"timestamp: {timestamp}\n")

    # Append to metrics_history.txt (always, regardless of checkpoint_type)
    history_path = os.path.join(checkpoint_dir, "metrics_history.txt")
    timestamp = datetime.now().strftime("%Y-%m-%d_%H:%M:%S")
    avg_map = (metrics.get("mAP_i2t", 0) + metrics.get("mAP_t2i", 0)) / 2
    with open(history_path, "a") as f:
        f.write(f"{timestamp}, round={round_num}, i2t={metrics.get('mAP_i2t', 0):.4f}, "
                f"t2i={metrics.get('mAP_t2i', 0):.4f}, avg={avg_map:.4f}\n")

    print(f"✓ Checkpoint ({checkpoint_type}) saved to {checkpoint_dir}")


def create_partition_files_for_flickr(
        num_of_partition: int,
        dataset_path: str,
        alpha: float = 0.1,
        seed: int = 1024,
        output_dir: str = PARTITION_DIR
):
    print(f"\n{'=' * 60}")
    print("CREATING PARTITION FILES (server-side)")
    print(f"{'=' * 60}")

    os.makedirs(output_dir, exist_ok=True)

    npz = np.load(dataset_path)

    dataset = HF_dataset.from_dict({
        "images": npz["images"],
        "texts": npz["tags"],
        "labels": npz["labels"]
    })

    total_samples = len(dataset)
    print(f"  Loaded {total_samples} samples")

    print(f"[2/4] Running K-means (K={num_of_partition})...")
    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    print(f"  Device for K-means: {device}")

    images_np = npz["images"]
    images_tensor = torch.from_numpy(images_np).to(device)
    clustering_model = KMeans(n_clusters=num_of_partition, mode="euclidean")
    pseudo_labels = clustering_model.fit_predict(images_tensor)
    print(f"  K-means completed")

    print(f"[3/4] Creating partitions...")
    dataset = dataset.add_column("pseudo_labels", pseudo_labels.cpu().numpy())
    dataset.set_format("torch", columns=["images", "texts", "labels", "pseudo_labels"])

    partitioner = DirichletPartitioner(
        num_partitions=num_of_partition,
        partition_by="pseudo_labels",
        alpha=alpha,
        seed=seed
    )
    partitioner.dataset = dataset

    print(f"[4/4] Saving partition files to {output_dir}/...")
    for partition_id in range(num_of_partition):
        client_partition = partitioner.load_partition(partition_id)
        client_partition.set_format("torch", columns=["images", "texts", "labels"])

        images = client_partition["images"]
        texts = client_partition["texts"]
        labels = client_partition["labels"]

        partition_path = os.path.join(output_dir, f"partition_{partition_id}_data.npz")
        np.savez(
            partition_path,
            images=images.numpy() if torch.is_tensor(images) else images,
            texts=texts.numpy() if torch.is_tensor(texts) else texts,
            labels=labels.numpy() if torch.is_tensor(labels) else labels
        )

        # Show progress for first 3 and last partition
        if partition_id < 3 or partition_id == num_of_partition - 1:
            print(f"  partition_{partition_id}_data.npz: {len(images)} samples")
        elif partition_id == 3:
            print(f"  ...")

    # Clean up GPU memory
    del images_tensor
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    print(f"\n{'=' * 60}")
    print("PARTITION FILES CREATED")
    print(f"{'=' * 60}\n")


def get_noniid_client_dataloader(
        num_of_client: int,
        partition_id: int,
        dataset_path: str,
        batch_size: int = 256,
        alpha: float = 0.1,
        query_ratio: float = 0.1,
        train_ratio: float = 0.25,
        seed: int = 1024
):
    """
    Convenience function to get a client's train/query/retrieval DataLoaders.

    This is the top-level function that combines all steps:
    1. Prepare federated dataset (first call only)
    2. Get client's partition using Dirichlet partitioning
    3. Split partition locally into train/query/retrieval
    4. Create PyTorch DataLoaders

    Args:
        num_of_client: Total number of clients
        partition_id: ID of the partition
        dataset_path: Path to NPZ dataset file
        batch_size: Batch size for DataLoaders
        alpha: Dirichlet parameter (lower = more non-IID)
        query_ratio: Query set proportion (default 0.1)
        train_ratio: Training set proportion (default 0.25)
        seed: Random seed for reproducibility

    Returns:
        dataloader: PyTorch DataLoader for the full local data
    """

    # Verify pre-computed partitions exist and match expected count
    if not os.path.exists(PARTITION_DIR):
        raise FileNotFoundError(
            f"Partition directory not found: {PARTITION_DIR}\n"
            f"Please run create_partition_files_for_flickr() on the server first."
        )

    partition_files = [f for f in os.listdir(PARTITION_DIR) if f.endswith("_data.npz")]
    num_partitions_found = len(partition_files)

    if num_partitions_found != num_of_client:
        raise ValueError(
            f"Expected {num_of_client} partitions, but found {num_partitions_found} in {PARTITION_DIR}\n"
            f"Please re-run create_partition_files_for_flickr() with num_of_partition={num_of_client}"
        )

    # Check if this client's partition file exists
    partition_file_path = os.path.join(PARTITION_DIR, f"partition_{partition_id}_data.npz")
    if not os.path.exists(partition_file_path):
        raise FileNotFoundError(
            f"Partition file for client {partition_id} not found!\n"
            f"Expected: {partition_file_path}"
        )

    # Load from pre-computed partition file
    partition_data = np.load(partition_file_path)

    # Create HuggingFace dataset from partition file
    client_partition = HF_dataset.from_dict({
        "images": partition_data["images"],
        "texts": partition_data["texts"],
        "labels": partition_data["labels"]
    })
    client_partition.set_format("torch", columns=["images", "texts", "labels"])

    # Split partition locally (use client_id as shuffle_seed for diversity)
    train_set, query_set, retrieval_set = split_client_partition_to_train_query_and_retrieval(
        client_partition, query_ratio, train_ratio, shuffle_seed=seed
    )

    class IndexedDataset(torch.utils.data.Dataset):
        """PyTorch Dataset wrapper using composition.

        Returns 4-tuple (images, texts, labels, idx) compatible with
        original PT-FUCH-P training loop expectations for NCE memory bank.
        """

        def __init__(self, hf_dataset):
            self._dataset = hf_dataset

        def __len__(self):
            return len(self._dataset)

        def __getitem__(self, idx):
            item = self._dataset[idx]
            return item["images"], item["texts"], item["labels"], idx

    # Create PyTorch DataLoader with indexed dataset
    # num_workers>0 enables parallel data loading (reduces CPU bottleneck)
    # pin_memory=True enables faster CPU->GPU transfers
    train_loader = DataLoader(
        IndexedDataset(train_set),
        batch_size=batch_size,
        shuffle=True,
        num_workers=4,  # Parallel data loading
        pin_memory=True  # Faster GPU transfers
    )
    # todo: query_loader and retrieval_loader add IndexedDataset, depends on before
    query_loader = DataLoader(
        IndexedDataset(query_set),
        batch_size=batch_size,
        shuffle=False,
        num_workers=2,  # Fewer workers for inference
        pin_memory=True
    )
    retrieval_loader = DataLoader(
        IndexedDataset(retrieval_set),
        batch_size=batch_size,
        shuffle=False,
        num_workers=2,
        pin_memory=True
    )

    return train_loader, query_loader, retrieval_loader


def split_client_partition_to_train_query_and_retrieval(
        client_partition: HF_dataset,
        query_ratio: float = 0.1,
        train_ratio: float = 0.25,
        shuffle_seed: int | None = None
) -> tuple[HF_dataset, HF_dataset, HF_dataset]:
    """
    Split a client's partition into train/query/retrieval sets (ORIGINAL DESIGN).

    **Important**: This follows the original PT-FUCH-P design where retrieval includes train data.
    - query: [0, query_size)
    - train: [query_size, query_size + train_size)
    - retrieval: [query_size, total_size) -> INCLUDES train data

    Each client independently shuffles and splits their data, ensuring:
    - Different clients have different data order (when shuffle_seed differs)
    - Within each client: train, query, retrieval are similar (non-IID preserved)
    - Across clients: data distributions differ (non-IID across clients)

    Args:
        client_partition: The client's data partition
        query_ratio: Proportion for query set (default 0.1 = 10%)
        train_ratio: Proportion for training set (default 0.25 = 25%)
        shuffle_seed: Random seed for shuffling (use client_id for diversity)

    Returns:
        Tuple of (train_set, query_set, retrieval_set) as HuggingFace Datasets
    """
    # Client-independent shuffle
    if shuffle_seed is not None:
        client_partition = client_partition.shuffle(seed=shuffle_seed)

    total_size = len(client_partition)
    query_size = int(total_size * query_ratio)
    train_size = int(total_size * train_ratio)

    # Sequential split: query -> train -> retrieval
    query_set = client_partition.select(range(0, query_size))
    train_set = client_partition.select(range(query_size, query_size + train_size))
    retrieval_set = client_partition.select(range(query_size, total_size))  # Original: includes train data

    # Preserve PyTorch format for split datasets
    train_set.set_format("torch", columns=["images", "texts", "labels"])
    query_set.set_format("torch", columns=["images", "texts", "labels"])
    retrieval_set.set_format("torch", columns=["images", "texts", "labels"])

    return train_set, query_set, retrieval_set


class AliasMethod:
    """Efficient O(1) sampling from multinomial distribution using Alias Method.

    Preprocessing: O(n) to build alias table
    Sampling: O(1) per sample (vs O(n) for naive cumulative sum method)

    This is critical for contrastive learning where we sample thousands of
    negatives per batch during training.

    Reference: https://hips.seas.harvard.edu/blog/2013/03/03/the-alias-method-efficient-sampling-with-many-discrete-outcomes/
    """

    def __init__(self, probs):
        """Build alias TABLE from probability distribution.

        Args:
            probs: Probability tensor (will be normalized if sum > 1)
        """
        if probs.sum() > 1:
            probs = probs / probs.sum()

        K = len(probs)
        self.prob = torch.zeros(K)  # Primary probability (scaled by K)
        self.alias = torch.zeros(K, dtype=torch.long)  # Alias index

        # Classify bins: scaled prob < 1 means "deficit" (needs filling)
        #                 scaled prob >= 1 means "surplus" (can give)
        smaller = []  # Deficit bins: K * p[i] < 1
        larger = []  # Surplus bins: K * p[i] >= 1

        for kk, prob in enumerate(probs):
            self.prob[kk] = K * prob  # Scale so uniform = 1.0
            if self.prob[kk] < 1.0:
                smaller.append(kk)
            else:
                larger.append(kk)

        # Greedy pairing: fill deficit bins by borrowing from surplus bins
        while len(smaller) > 0 and len(larger) > 0:
            small = smaller.pop()  # Deficit bin
            large = larger.pop()  # Surplus bin

            self.alias[small] = large  # Setup alias link
            # Transfer probability: large fills small to 1.0
            self.prob[large] = (self.prob[large] - 1.0) + self.prob[small]

            # Re-classify large (might become deficit after giving)
            if self.prob[large] < 1.0:
                smaller.append(large)
            else:
                larger.append(large)

        # Handle any remaining bins (numerical precision)
        for last_one in smaller + larger:
            self.prob[last_one] = 1.0

    def to(self, device):
        """Move tensors to the specified device."""
        self.prob = self.prob.to(device)
        self.alias = self.alias.to(device)
        return self

    def draw(self, N):
        """Draw N samples from the multinomial distribution in O(1) per sample.

        Sampling algorithm:
            1. Pick random index kk uniformly from [0, K)
            2. With probability q[kk], return kk (primary)
            3. Otherwise, return alias[kk] (alias)

        Args:
            N: Number of samples to draw

        Returns:
            Tensor of shape (N,) containing sampled indices
        """
        K = self.alias.size(0)

        # Step 1: Pick K random indices uniformly
        kk = torch.zeros(N, dtype=torch.long, device=self.prob.device).random_(0, K)

        # Step 2: Get prob and alias for chosen indices
        prob = self.prob.index_select(0, kk)
        alias = self.alias.index_select(0, kk)

        # Step 3: Bernoulli trial - b=1 use primary (kk), b=0 use alias
        b = torch.bernoulli(prob)
        oq = kk.mul(b.long())  # Primary choice when b=1
        oj = alias.mul((1 - b).long())  # Alias choice when b=0

        return oq + oj  # One is always zero, so this is effectively XOR


class NCEAverage(nn.Module):
    """Memory Bank for contrastive learning with efficient negative sampling.

    Problem: Contrastive Learning needs amounts (4000+) of negative samples, while
    the amount of samples in a single batch is usually not enough (256).

    Solution: maintain a "memory bank" to store the history samples


    Memory Bank: (K=4096, embedding_dim=16)
    ┌─────────┬─────────┬─────────┬─── ... ─────┐
    │sample 0  │sample 1   │sample 2  │sample 4095│
    │ vec[16]    │ vec[16]    │ vec[16]    │ vec[16]       │
    └─────────┴─────────┴─────────┴─── ... ─────┘
    # todo: 确保 NCEAverage 的 outputSize（memory bank 大小） ≥ len(train_set)，否则会出现 index out of range
    While each training:
    1. use AliasMethod to sample K+1 samples
    2. calculate similarity between current batch and memory samples
    3. use the fused embedding of current batch to update memory

    Args:
        inputSize: Hash code dimension
        outputSize: Memory bank size (number of stored samples, e.g., 4096)
        K: Number of negative samples to draw per positive
        T: Temperature for similarity scaling (lower = sharper distribution)
        momentum: Update coefficient for memory (0-1, higher = more stable)
        use_softmax: Whether to use softmax or exp normalization
        device: Target device for tensors
    """

    def __init__(self, inputSize, outputSize, K, T=0.07, momentum=0.5, use_softmax=True, device=None):
        super(NCEAverage, self).__init__()

        self.nLem = outputSize  # Memory bank capacity
        self.unigrams = torch.ones(self.nLem)  # Uniform distribution for AliasMethod
        self.multinomial = AliasMethod(self.unigrams)
        if device is not None:
            self.multinomial = self.multinomial.to(device)
        self.K = K  # Number of negatives per positive sample
        self.use_softmax = use_softmax

        # params buffer: [K, T*sqrt(inputSize), Z_l, Z_ab, momentum]
        # Z_l, Z_ab are normalization constants (computed on first forward if < 0)
        self.register_buffer('params', torch.tensor([K, T * math.sqrt(inputSize), -1, -1, momentum]))

        # Initialize memory with random normalized embeddings
        stdv = 1. / math.sqrt(inputSize / 3)
        rnd = torch.randn(outputSize, inputSize).mul_(2 * stdv).add_(-stdv)
        self.register_buffer('memory', F.normalize(rnd.sign(), dim=1))

    def update_memory(self, data):
        """Direct replacement update for memory (not used in momentum mode).

        Args:
            data: List/tensor of embeddings to store
        """
        memory = 0
        for i in range(len(data)):
            memory += data[i]
        # todo: 这里因为memory = 0的初始化导致这个warning，可能和类型注解有关
        memory /= memory.norm(dim=1, keepdim=True)
        self.memory.mul_(0).add_(memory)  # Clear and set new value

    def forward(self, l, ab, y, idx=None, epoch=None):
        # images_outputs, texts_outputs, torch.cat(idx* len(images)), epoch=epoch-args.warmup_epoch
        K = int(self.params[0].item())
        T = self.params[1].item()
        Z_l = self.params[2].item()
        Z_ab = self.params[3].item()

        momentum = self.params[4].item() if (epoch is None) else (0 if epoch < 0 else self.params[4].item())
        batchSize = l.size(0)
        outputSize = self.memory.size(0)
        inputSize = self.memory.size(1)

        # score computation
        if idx is None:
            idx = self.multinomial.draw(batchSize * (self.K + 1)).view(batchSize, -1)

            idx.select(1, 0).copy_(y.data)
        # sample
        if momentum <= 0:
            weight = (l + ab) / 2.
            inx = torch.stack([torch.arange(batchSize)] * batchSize)
            inx = torch.cat(
                [torch.arange(batchSize).view([-1, 1]), inx[torch.eye(batchSize) == 0].view([batchSize, -1])],
                dim=1).to(weight.device).view([-1])
            weight = weight[inx].view([batchSize, batchSize, -1])
        else:
            weight = torch.index_select(self.memory, 0, idx.view(-1)).detach().view(batchSize, K + 1, inputSize)

        weight = weight.sign_()
        out_ab = torch.bmm(weight, ab.view(batchSize, inputSize, 1))
        # sample
        out_l = torch.bmm(weight, l.view(batchSize, inputSize, 1))
        if self.use_softmax:
            out_ab = torch.div(out_ab, T)
            out_l = torch.div(out_l, T)
            out_l = out_l.contiguous()
            out_ab = out_ab.contiguous()
        else:
            out_ab = torch.exp(torch.div(out_ab, T))
            out_l = torch.exp(torch.div(out_l, T))
            # set Z_0 if haven't been set yet,
            # Z_0 is used as a constant approximation of Z, to scale the probs
            if Z_l < 0:
                self.params[2] = out_l.mean() * outputSize
                Z_l = self.params[2].clone().detach().item()
                print("normalization constant Z_l is set to {:.1f}".format(Z_l))
            if Z_ab < 0:
                self.params[3] = out_ab.mean() * outputSize
                Z_ab = self.params[3].clone().detach().item()
                print("normalization constant Z_ab is set to {:.1f}".format(Z_ab))
            # compute out_l, out_ab
            out_l = torch.div(out_l, Z_l).contiguous()
            out_ab = torch.div(out_ab, Z_ab).contiguous()

        # # update memory
        with torch.no_grad():
            l = (l + ab) / 2.  # fused feature
            l.div_(l.norm(dim=1, keepdim=True))
            l_pos = torch.index_select(self.memory, 0, y.view(-1))
            l_pos.mul_(momentum)
            l_pos.add_(torch.mul(l, 1 - momentum))
            l_pos = l_pos.div_(l_pos.norm(dim=1, keepdim=True))
            self.memory.index_copy_(0, y, l_pos)

        return out_l, out_ab


# class NCESoftmaxLoss(nn.Module):
#     """Softmax cross-entropy loss (a.k.a., info-NCE loss in CPC paper)"""
#
#     def __init__(self):
#         super().__init__()
#
#     def forward(self, x):
#         """Compute Info-NCE loss assuming positive sample is at index 0.
#
#         Args:
#             x: Logits tensor of shape (batch_size, K+1) where K+1 includes
#                1 positive sample at index 0 and K negative samples
#
#         Returns:
#             Scalar loss value (negative log probability of positive sample)
#         """
#
#         # equal to F.cross_entropy(x_logits, torch.zeros(batch_size, dtype=torch.long))
#         x = x.softmax(1)
#         return -x[:, 0].log().mean()


class ContrastiveLoss(nn.Module):
    """Margin-based contrastive loss for cross-modal hashing.

    Enforces that positive pairs (image-text of same sample) have higher
    similarity than negative pairs by at least a specified margin.

    Two operating modes:
        - s=None: Single-modal mode (pre-computed scores, positive at index 0)
        - s provided: Dual-modal mode (bidirectional contrastive between image and text)

    Note: The 'order' similarity measure in original code is NEVER used,
    default is always dot product similarity.
    """

    def __init__(self, margin=0, shift=2., max_violation=False):
        super().__init__()
        self.margin = margin
        self.shift = shift
        self.max_violation = max_violation
        # Default similarity: dot product (order_sim is never used in original code)
        self.sim = lambda x, y: x.mm(y.t())
        # self.count = 0

    # def set_margin(self, margin):
    #     """Update margin parameter."""
    #     self.margin = margin

    # def loss_func(self, cost, tau):
    #     """Helper for computing exponential softmax loss."""
    #     cost_exp = (cost - cost.diag().view([-1, 1])).exp()
    #     mask = cost.diag().diag() == 0
    #     return cost[mask].sum() / (cost.shape[0] * (cost.shape[0] - 1))

    def forward(self, im, s=None, tau=1., lab=None):
        """Compute contrastive loss.

        Args:
            im: Image hash codes or precomputed scores (batch_size, dim)
            s: Text hash codes (batch_size, dim), None for single-modal mode
            tau: Temperature for softmax scaling
            lab: Not used (kept for compatibility)

        Returns:
            Scalar loss value
        """
        if s is None:
            # Mode 1: Single-modal with pre-computed scores
            # Assume im[:, 0] contains positive sample similarities
            scores = im
            diagonal = im[:, 0].view(im.size(0), 1)
            d1 = diagonal.expand_as(scores)

            cost = (self.margin + scores - d1).clamp(min=0)

            if self.max_violation:
                cost = cost.max(1)[0]

            return cost.sum()
        else:
            # Mode 2: Dual-modal bidirectional contrastive loss
            # Compute similarity matrix: scores[i,j] = sim(im[i], s[j])
            scores = self.sim(im, s)
            # self.count += 1

            # Image-side: im as anchor, s as positive
            diagonal = scores.diag().view(im.size(0), 1)
            d1 = diagonal.expand_as(scores)
            d2 = diagonal.t().expand_as(scores)

            mask_s = (scores >= (d1 - self.margin)).float().detach()
            cost_s = scores * mask_s + (1. - mask_s) * (scores - self.shift)

            # Text-side: s as anchor, im as positive
            mask_im = (scores >= (d2 - self.margin)).float().detach()
            cost_im = scores * mask_im + (1. - mask_im) * (scores - self.shift)

            # Temperature-scaled softmax loss
            loss = (-cost_s.diag() + tau * (cost_s / tau).exp().sum(1).log() + self.margin).mean() + \
                   (-cost_im.diag() + tau * (cost_im / tau).exp().sum(0).log() + self.margin).mean()

            return loss


class NCESoftmaxLoss(nn.Module):

    # NCESoftmaxLoss - Info-NCE loss for contrastive learning
    # Based on DeepWiki: 11_Contrastive_Learning_Infrastructure.md
    # Loss = -softmax(x)[:, 0].log().mean()
    # where x[:, 0] is positive pair similarity, x[:, 1:] are K negatives
    def __init__(self):
        super(NCESoftmaxLoss, self).__init__()

    def forward(self, x):
        """
        Args:
            x: tensor of shape [batch_size, K+1] containing similarity scores
               where column 0 is positive pair, columns 1-K are negatives
        Returns:
            loss: scalar - negative log-likelihood of positive pair
        """
        # Apply softmax to get probabilities
        probs = x.softmax(1)
        # Select positive pair probability (first column)
        # and compute negative log-likelihood
        return -probs[:, 0].log().mean()


def update_queue(queue, fused, use_the_queue=True, batch_size=256, max_size=None):
    """
    Sliding window queue update from original PT-FUCH-P.

    Args:
        queue: Existing queue tensor or None (first batch)
        fused: New fused embeddings [batch_size, dim]
        use_the_queue: Whether to use queue (for initialization)
        batch_size: Batch size for sliding window
        max_size: Maximum queue size (prevents unbounded growth)

    Returns:
        Tuple of (updated_queue, output_embeddings)
    """
    fuse2 = fused.detach()
    out = fused.detach()

    if queue is not None:  # No queue in first round
        # Use queue if: already using it OR queue not full (zeros at end)
        if use_the_queue or not torch.all(queue[-1, :] == 0):
            use_the_queue = True
            # Concatenate queue with new embeddings
            out = torch.cat((queue, fused.detach()))

            # Enforce hard limit to prevent unbounded growth
            if max_size is not None and out.shape[0] > max_size:
                # Keep only the most recent max_size samples
                out = out[-max_size:]

        # Slide window if full batch received
        if fused.shape[0] == batch_size:
            queue[batch_size:] = queue[:-batch_size].clone()  # Shift: move old samples forward
            queue[:batch_size] = fuse2  # Put new at beginning
        else:
            queue = out

    return queue, out


def cluster_contrast(
        fused: torch.Tensor,
        centroid: torch.Tensor,
        labels: torch.Tensor,
        bs: int,
        nce_mode: int = 0,
        device: torch.device = None
) -> torch.Tensor:
    """
    Cluster contrastive loss - InstProtoCLR from paper.

    Pulls instances toward their assigned cluster centroids while
    pushing away from other clusters.

    Args:
        fused: Normalized embeddings [batch_size, embedding_dim]
        centroid: Cluster centroids [num_clusters, embedding_dim]
        labels: Cluster assignment labels [batch_size]
        bs: Batch size
        nce_mode: Loss mode (0=NLL, 1=NCE with log-sum-exp)
        device: Device for tensor operations

    Returns:
        Scalar cluster loss value
    """
    # Step 1: Compute similarities [bs, num_clusters]
    S = torch.matmul(fused, centroid.t())

    # Step 2: Create one-hot target matrix
    target = torch.zeros(bs, centroid.shape[0], dtype=S.dtype, device=S.device if device is None else device)
    target[range(target.shape[0]), labels] = 1

    # Step 3: Reduce positive similarity (makes it "harder")
    S = S - target * 0.001

    # Step 4: Compute loss based on mode
    if nce_mode == 0:
        # Mode 0: NLL loss (simple)
        I2C_loss = F.nll_loss(F.log_softmax(S, dim=1), labels)
    else:
        # Mode 1: NCE-style loss with log-sum-exp
        S_reshaped = S.view(S.shape[0], S.shape[1], -1)

        # Numerator: positive pairs (reduced by 0.001)
        nominator = S_reshaped * target[:, :, None]
        nominator = nominator.sum(dim=1)
        nominator = torch.logsumexp(nominator, dim=1)

        # Denominator: all pairs
        denominator = S_reshaped.view(S.shape[0], -1)
        denominator = torch.logsumexp(denominator, dim=1)

        I2C_loss = torch.mean(denominator - nominator)

    return I2C_loss


def js_loss(x1, x2, xa, t=0.1, t2=0.01):
    """
    Jensen-Shannon divergence loss for prototype alignment.

    Args:
        x1: Features from modality 1 [batch_size, dim]
        x2: Features from modality 2 [batch_size, dim]
        xa: Anchor/proxy features (e.g., prototypes) [num_protos, dim]
        t: Temperature for input softmax (default 0.1)
        t2: Temperature for target softmax (default 0.01)

    Returns:
        JS divergence loss (scalar)
    """
    pred_sim1 = torch.mm(F.normalize(x1, dim=1), F.normalize(xa, dim=1).t())
    inputs1 = F.log_softmax(pred_sim1 / t, dim=1)
    pred_sim2 = torch.mm(F.normalize(x2, dim=1), F.normalize(xa, dim=1).t())
    inputs2 = F.log_softmax(pred_sim2 / t, dim=1)
    target_js = (F.softmax(pred_sim1 / t2, dim=1) + F.softmax(pred_sim2 / t2, dim=1)) / 2
    js_loss1 = F.kl_div(inputs1, target_js, reduction="batchmean")
    js_loss2 = F.kl_div(inputs2, target_js, reduction="batchmean")
    return (js_loss1 + js_loss2) / 2.0


# ------------------------------------

def compress(
        dataloader: torch.utils.data.DataLoader,
        imgNet: torch.nn.Module,
        txtNet: torch.nn.Module,
        device: torch.device = None
):
    """
    get binary hash code form dataloader： -1. 1
    """
    hash_img_list = []
    hash_txt_list = []
    labels_list = []
    for images_Fs, texts_Fs, labels, _ in dataloader:
        # for images_Fs, texts_Fs, labels in dataloader:
        with torch.no_grad():
            images_Fs = images_Fs.to(device)
            texts_Fs = texts_Fs.to(device)
            _, hash_img = imgNet(images_Fs)
            _, hash_txt = txtNet(texts_Fs)

        hash_img = torch.sign(hash_img)
        hash_txt = torch.sign(hash_txt)

        # todo: does there need a tolist() func?
        hash_img_list.append(hash_img.detach().cpu().numpy())
        hash_txt_list.append(hash_txt.detach().cpu().numpy())
        labels_list.append(labels.detach().cpu().numpy())

    hash_img_all = np.concatenate(hash_img_list, axis=0)
    hash_txt_all = np.concatenate(hash_txt_list, axis=0)
    labels_all = np.concatenate(labels_list, axis=0)
    return hash_img_all, hash_txt_all, labels_all


def get_hamming_dist(B1, B2):
    """Calculate Hamming distance between binary codes {-1, +1}."""
    leng = B1.shape[1]
    return 0.5 * (leng - np.dot(B1, B2.T))


# todo: 检验这个公式，grok说这个公式写反了
def calculate_topK_mAP(
        binary_query: np.ndarray,
        binary_retrieval: np.ndarray,
        label_query: np.ndarray,
        label_retrieval: np.ndarray,
        topK: int = 50
):
    """Calculate Mean Average Precision at top-K for cross-modal retrieval.

    For each query: rank by Hamming distance, compute AP@K, average across queries.
    Items are relevant if they share ≥1 label (multi-label setting).

    Returns:
        MAP score in range [0, 1]
    """
    num_queries = binary_query.shape[0]
    top_K_mAP = 0.0

    for query_idx in range(num_queries):
        # Ground truth (relative matric): items sharing ≥1 label with query
        ground_truth = (np.dot(label_query[query_idx], label_retrieval.T) > 0)

        # Rank by Hamming distance (ascending)
        hamming_dist = get_hamming_dist(binary_query[query_idx:query_idx + 1], binary_retrieval)[0]
        indices = np.argsort(hamming_dist)  # increasing order by hamming dist

        # Reorder and take top-K
        ground_truth = ground_truth[indices]
        ground_truth_topK = ground_truth[0:topK]

        # Skip if no relevant items in top-K
        topK_sum = int(ground_truth_topK.sum())  # Convert to int for np.linspace
        if topK_sum == 0:
            continue

        # Average Precision: mean([1, 2, ..., k] / [pos_1, pos_2, ..., pos_k])
        tindex = np.where(ground_truth_topK == 1)[0] + 1.0
        count = np.linspace(1, topK_sum, topK_sum)
        top_K_mAP += np.mean(count / tindex)

    return top_K_mAP / num_queries


def train_fn(
        run_config_dict: Dict[str, Any],
        device: torch.device,
        dataloader_train: DataLoader,
        imgNet_g: torch.nn.Module,
        txtNet_g: torch.nn.Module,
        imgNet_p: torch.nn.Module,
        txtNet_p: torch.nn.Module,
):
    """Execute 4-phase training process for a client.

        Phase 1: Train private projectors to capture local data characteristics while maintaining
                alignment with global models through knowledge distillation.
                Loss = Base Contrastive + Cluster Contrastive + Knowledge Distillation
                Components:
                    - NCE loss: Info-NCE with memory bank (K=4096, T=0.9)
                    - Margin loss: Contrastive regularization (margin=0.2, shift=1.0)
                    - Cluster loss: Instance-to-cluster alignment (K=24 centroids)
                    - KD loss: MSE(student_similarity, teacher_similarity) / cluster_loss

        Phase 2: Train global models with prototype alignment to enable collaborative learning.
                Loss = Base Contrastive + JS Divergence (Global) + JS Divergence (Local)
                Components:
                    - NCE loss: Info-NCE with memory bank
                    - Margin loss: Contrastive regularization
                    - JS divergence (global): Aligns features with global_avg_protos (t=0.26, t2=0.81)
                    - JS divergence (local): Aligns features with local_prototypes (t=0.26, t2=0.81)

        Phase 3: Fine-tune text model only to address modality-specific challenges.
                Loss = Base Contrastive
                Components:
                    - NCE loss: Info-NCE with memory bank
                    - Margin loss: Contrastive regularization
                Note: imgNet frozen (VGG-F features already high-quality)

        Phase 4: Compute local prototypes via K-Means clustering on fused embeddings.
                No training (inference mode only).
                Process:
                    - Extract embeddings from private projectors
                    - Fused: (hid_img + hid_txt) / 2
                    - K-Means clustering (n_clusters=24, mode='cosine')
                    - Return centroids for server aggregation

        Args:
            dataloader_train:
            run_config_dict: Configuration dict from pyproject.toml (hyperparameters)
            device: Accelerator device (cuda/cpu)
            imgNet_g: Global image hashing model (shared across clients, aggregated on server)
            txtNet_g: Global text hashing model (shared across clients, aggregated on server)
            imgNet_p: Private image projector (client-specific, not aggregated)
            txtNet_p: Private text projector (client-specific, not aggregated)

        Returns:
            Updated models and computed prototypes for server aggregation

        """

    imgNet_g.to(device)
    txtNet_g.to(device)
    imgNet_p.to(device)
    txtNet_p.to(device)

    optimizer_imgNet_g = torch.optim.Adam(imgNet_g.parameters(), lr=run_config_dict['learning_rate_img'])
    optimizer_txtNet_g = torch.optim.Adam(txtNet_g.parameters(), lr=run_config_dict['learning_rate_txt'])
    optimizer_imgNet_p = torch.optim.Adam(imgNet_p.parameters(), lr=run_config_dict["learning_rate_img_private"])
    optimizer_txtNet_p = torch.optim.Adam(txtNet_p.parameters(), lr=run_config_dict["learning_rate_txt_private"])

    #######################################################
    # PHASE 1: Teacher and Student 👩🏻‍🏫 & 👨🏻‍🎓
    # 1. Base Contrastive Loss
    # 2. Cluster Contrastive Loss
    # 3. Knowledge Distillation Loss
    #######################################################
    # Assign roles and configure
    print("phase 1 training started...")
    # imgNet_g = imgNet_g
    # txtNet_g = txtNet_g
    # imgNet_p = imgNet_p
    # txtNet_p = txtNet_p

    imgNet_g.eval()
    imgNet_g.requires_grad_(False)
    txtNet_g.eval()
    txtNet_g.requires_grad_(False)

    imgNet_p.train()
    txtNet_p.train()

    # set an optimizer: fix, do not change
    # print("creating optimizers for student model...")
    # assert isinstance(run_config_dict, dict), f"run_config_dict should be a dict, got {type(run_config_dict)}"

    # optimizer_imgNet_p = optimizer_imgNet_p
    # optimizer_txtNet_p = optimizer_txtNet_p

    # prepare the loss infrastructure
    nce_average = NCEAverage(
        inputSize=run_config_dict["bit"],
        outputSize=run_config_dict["K"],  # Memory bank size (4096)
        K=run_config_dict["K"],
        T=run_config_dict["T"],
        momentum=run_config_dict["momentum"],
        use_softmax=True,
        device=device
    ).to(device)

    nce_criterion = NCESoftmaxLoss()

    margin_loss = ContrastiveLoss(
        margin=run_config_dict["margin"],
        shift=run_config_dict["shift"]
    )

    # Pre-allocate queue on GPU with the correct size
    # Queue stores fused embeddings for K-means clustering
    samples_per_cluster = 50
    max_queue_size = run_config_dict["num_clusters"] * samples_per_cluster
    embedding_dim = run_config_dict["bit"]  # Hash code dimension

    # Initialize queue on GPU (not CPU!)
    queue_v_local = torch.zeros(max_queue_size, embedding_dim, device=device)
    use_the_queue = False  # Will become True after queue has real data

    print("ready to get into phase 1 training epoch")
    for epoch in range(run_config_dict["local_epochs_private"]):
        # print(f"phase 1: epoch {epoch}")
        # for batch_idx, (images_Fs, texts_Fs, labels, indices) in enumerate(dataloader_train):
        for batch_idx, (images_Fs, texts_Fs, _, indices) in enumerate(dataloader_train):
            # print(f"phase 1: batch {batch_idx}")
            # print(f"phase 1: indices {indices}")

            # Move batch data to device (non_blocking for async transfer)
            images_Fs = images_Fs.to(device, non_blocking=True)
            texts_Fs = texts_Fs.to(device, non_blocking=True)
            indices = indices.to(device, non_blocking=True)

            hid_img, hash_img_p = imgNet_p(images_Fs)
            hid_txt, hash_txt_p = txtNet_p(texts_Fs)
            _, hash_img_g = imgNet_g(images_Fs)
            _, hash_txt_g = txtNet_g(texts_Fs)

            # print("phase 1: nce_average")  # REMOVED: Causes CPU-GPU sync
            out_l, out_ab = nce_average(
                l=hash_img_p,
                ab=hash_txt_p,
                y=indices,
                idx=None,
                epoch=run_config_dict["warmup_epoch"]
            )

            # Compute NCE loss (negative log-likelihood of positive)
            l_loss = nce_criterion(out_l)  # Image→text direction
            ab_loss = nce_criterion(out_ab)  # Text→image direction

            Lc = l_loss + ab_loss
            Lr = margin_loss(hash_img_p, hash_txt_p)
            loss = Lc * run_config_dict["alpha"] + Lr * (1 - run_config_dict["alpha"])

            fused = (hid_img + hid_txt) / 2
            fused = F.normalize(fused)

            # enqueue fused image-text features (fused) for subsequent K-Means
            # print("phase 1: queue")  # REMOVED: Causes CPU-GPU sync
            # Limit queue size to prevent unbounded memory growth
            # Use num_clusters to determine reasonable queue size (e.g., 50 samples per cluster)

            queue_v_local, queue_out_embeddings = update_queue(
                queue=queue_v_local,
                fused=fused,
                use_the_queue=use_the_queue,
                batch_size=run_config_dict["batch_size"],
                max_size=max_queue_size,
            )
            use_the_queue = True

            # GPU K-means: Ensure data stays on GPU for clustering
            # queue_out_embeddings is already on GPU (from model outputs)
            # fast_pytorch_kmeans automatically uses GPU if input is on GPU
            # kmeans_model = KMeans(n_clusters=run_config_dict["num_clusters"], mode="cosine")
            kmeans_model = KMeans(n_clusters=run_config_dict["num_clusters"], mode="euclidean")
            cluster_labels = kmeans_model.fit_predict(queue_out_embeddings)
            centroids = kmeans_model.centroids

            # DEBUG: Check if K-means is actually using GPU
            # Remove these prints after confirming GPU usage
            if batch_idx == 0:  # Only check first batch
                print(f"K-means input device: {queue_out_embeddings.device}")
                print(f"K-means centroids device: {centroids.device}")
                print(f"queue_out_embeddings shape: {queue_out_embeddings.shape}")
                print(f"cluster_labels shape: {cluster_labels.shape}")

            # Get cluster labels ONLY for the current batch (last batch_size samples)
            # queue_out_embeddings contains accumulated samples, current batch is at the end
            batch_size = images_Fs.size(0)
            current_batch_labels = cluster_labels[-batch_size:]  # Shape: [batch_size]

            # Cluster loss for images: eqn 3
            "phase 1 eqn 3"
            cluster_loss_img = cluster_contrast(
                fused=F.normalize(hid_img),
                centroid=centroids,
                labels=current_batch_labels,  # Use labels for current batch only
                bs=batch_size,
                nce_mode=0,  # 0 = NLL loss
                device=device
            )

            # Cluster loss for texts: eqn3
            cluster_loss_txt = cluster_contrast(
                fused=F.normalize(hid_txt),
                centroid=centroids,
                labels=current_batch_labels,  # Use labels for current batch only
                bs=batch_size,
                nce_mode=0,
                device=device
            )

            # Total cluster loss: eqn(4)
            # print("phase 1 eqn 4")  # REMOVED: Causes CPU-GPU sync
            cluster_loss = cluster_loss_img + cluster_loss_txt

            # eqn (5)
            # print("phase 1 eqn 5")  # REMOVED: Causes CPU-GPU sync
            img_stu_norm = F.normalize(hash_img_p)
            txt_stu_norm = F.normalize(hash_txt_p)
            img_tea_norm = F.normalize(hash_img_g)
            txt_tea_norm = F.normalize(hash_txt_g)

            mse_loss_fn = nn.MSELoss().to(device)
            loss_kd_s = mse_loss_fn(img_stu_norm.mm(img_stu_norm.t()), img_tea_norm.mm(img_tea_norm.t())) + \
                        mse_loss_fn(txt_stu_norm.mm(txt_stu_norm.t()), txt_tea_norm.mm(txt_tea_norm.t())) + \
                        mse_loss_fn(img_stu_norm.mm(txt_stu_norm.t()), img_tea_norm.mm(txt_tea_norm.t())) + \
                        mse_loss_fn(txt_stu_norm.mm(img_stu_norm.t()), txt_tea_norm.mm(img_tea_norm.t()))

            loss_phase_1 = loss + cluster_loss + loss_kd_s
            optimizer_imgNet_p.zero_grad()
            optimizer_txtNet_p.zero_grad()
            loss_phase_1.backward()
            clip_grad_norm_(imgNet_p.parameters(), 1.)
            clip_grad_norm_(txtNet_p.parameters(), 1.)
            optimizer_imgNet_p.step()
            optimizer_txtNet_p.step()

            # print(f"phase 1 epoch {epoch} finished !")

    print("phase 1 finished !")

    imgNet_g.train()
    imgNet_g.requires_grad_(True)
    txtNet_g.train()
    txtNet_g.requires_grad_(True)

    imgNet_p.eval()
    txtNet_p.eval()

    # Pre-allocate queue on GPU for Phase 2 (same as Phase 1)
    samples_per_cluster = 50
    max_queue_size = run_config_dict["num_clusters"] * samples_per_cluster
    embedding_dim = run_config_dict["bit"]

    queue_v_local = torch.zeros(max_queue_size, embedding_dim, device=device)
    use_the_queue = False

    print("get ready to get into phase 2 training")
    for epoch in range(run_config_dict["local_epochs"]):
        print(f"phase 2: epoch {epoch}")
        for batch_idx, (images_Fs, texts_Fs, labels, indices) in enumerate(dataloader_train):
            # Use non_blocking=True for async CPU->GPU transfers when using pin_memory
            images_Fs = images_Fs.to(device, non_blocking=True)
            texts_Fs = texts_Fs.to(device, non_blocking=True)
            indices = indices.to(device, non_blocking=True)

            hid_img, hash_img = imgNet_g(images_Fs)
            hid_txt, hash_txt = txtNet_g(texts_Fs)

            out_l, out_ab = nce_average(
                l=hash_img,
                ab=hash_txt,
                y=indices,
                idx=None,
                epoch=run_config_dict["warmup_epoch"]
            )

            l_loss = nce_criterion(out_l)
            ab_loss = nce_criterion(out_ab)
            Lc = l_loss + ab_loss
            Lr = margin_loss(hash_img, hash_txt)
            loss = Lc * run_config_dict["alpha"] + (1 - run_config_dict["alpha"]) * Lr

            loss_RG = torch.tensor(0.0, device=device)
            loss_RL = torch.tensor(0.0, device=device)

            global_prototypes = run_config_dict.get("global_prototypes", None)
            if global_prototypes is not None:
                # Server sends flattened 1D list, reshape back to (num_clusters, bit)
                global_prototypes = torch.from_numpy(global_prototypes).to(device) \
                    if isinstance(global_prototypes, np.ndarray) \
                    else torch.tensor(global_prototypes, device=device)
                global_prototypes = global_prototypes.reshape(run_config_dict["num_clusters"], -1)

                hid_img_p, hash_img_p = imgNet_p(images_Fs)
                hid_txt_p, hash_txt_p = txtNet_p(texts_Fs)
                fused = (hid_img_p + hid_txt_p) / 2
                fused = F.normalize(fused)

                queue_v_local, queue_out_embeddings = update_queue(
                    queue=queue_v_local,
                    fused=fused,
                    use_the_queue=use_the_queue,
                    batch_size=run_config_dict["batch_size"],
                    max_size=max_queue_size
                )

                use_the_queue = True

                # GPU K-means for local prototypes (same as Phase 1)
                # kmeans_model = KMeans(n_clusters=run_config_dict["num_clusters"], mode="cosine")
                kmeans_model = KMeans(n_clusters=run_config_dict["num_clusters"], mode="euclidean")
                kmeans_model.fit(queue_out_embeddings)
                local_prototypes = kmeans_model.centroids

                # DEBUG: Check if K-means is actually using GPU (Phase 2)
                if batch_idx == 0 and epoch == 0:  # Only check first batch of first epoch
                    print(f"Phase 2 K-means input device: {queue_out_embeddings.device}")
                    print(f"Phase 2 K-means local_prototypes device: {local_prototypes.device}")

                loss_RG = js_loss(
                    x1=hid_img,
                    x2=hid_txt,
                    xa=global_prototypes,
                    t=run_config_dict["temperature"],
                    t2=run_config_dict["ts"]
                )

                loss_RL = js_loss(
                    x1=hid_img,
                    x2=hid_txt,
                    xa=local_prototypes,
                    t=run_config_dict["temperature"],
                    t2=run_config_dict["ss"]
                )

            loss_phase_2 = loss + loss_RG + loss_RL

            optimizer_imgNet_g.zero_grad()
            optimizer_txtNet_g.zero_grad()
            loss_phase_2.backward()
            clip_grad_norm_(imgNet_g.parameters(), 1.)
            clip_grad_norm_(txtNet_g.parameters(), 1.)

            optimizer_imgNet_g.step()
            optimizer_txtNet_g.step()

    print("phase 2 finished !")

    # Phase 3
    imgNet_g.eval()
    imgNet_g.requires_grad_(False)
    txtNet_g.train()

    for epoch in range(run_config_dict["local_epochs"]):
        for batch_idx, (images_Fs, texts_Fs, labels, indices) in enumerate(dataloader_train):
            # Use non_blocking=True for async CPU->GPU transfers
            img_Fs = images_Fs.to(device, non_blocking=True)
            texts_Fs = texts_Fs.to(device, non_blocking=True)
            indices = indices.to(device, non_blocking=True)

            hid_img_g, hash_img_g = imgNet_g(img_Fs)
            hid_txt_g, hash_txt_g = txtNet_g(texts_Fs)

            out_l, out_ab = nce_average(
                l=hash_img_g,
                ab=hash_txt_g,
                y=indices,
                epoch=run_config_dict["warmup_epoch"]
            )
            l_loss = nce_criterion(out_l)
            ab_loss = nce_criterion(out_ab)

            Lc = l_loss + ab_loss
            Lr = margin_loss(hash_img_g, hash_txt_g)

            loss_phase_3 = Lc * run_config_dict["alpha"] + Lr * (1 - run_config_dict["alpha"])
            optimizer_txtNet_g.zero_grad()
            # todo: 不知道为什么这里.backforward没有补全提示，难道因为loss_phase_3是int类型和其它的不一样，等下要注意一下有没有可能报错
            loss_phase_3.backward()
            optimizer_txtNet_g.step()

        print("phase 3 finished !")

    # phase 4
    with torch.no_grad():
        imgNet_p.eval()
        txtNet_p.eval()

        projector_fuse_bank = []  # fused feature is used to perform a cluster to get local prototypes
        n_samples = 0  # number of samples in bank
        bank_size = len(dataloader_train.dataset)  # ✅ Fix: Get actual dataset size, not number of batches

        for batch_idx, (images_Fs, texts_Fs, _, indices) in enumerate(dataloader_train):
            # Use non_blocking=True for async CPU->GPU transfers
            img_Fs = images_Fs.to(device, non_blocking=True)
            texts_Fs = texts_Fs.to(device, non_blocking=True)
            if n_samples >= bank_size:
                break
            hid_img, _ = imgNet_p(img_Fs)
            hid_txt, _ = txtNet_p(texts_Fs)
            fused = (hid_img + hid_txt) / 2
            fused = F.normalize(fused)
            projector_fuse_bank.append(fused)
            n_samples += len(indices)
        local_embeddings = torch.cat(projector_fuse_bank, dim=0).contiguous()
        local_embeddings = local_embeddings[:bank_size]

        # kmeans_model = KMeans(n_clusters=run_config_dict["num_clusters"], mode="cosine")
        kmeans_model = KMeans(n_clusters=run_config_dict["num_clusters"], mode="euclidean")
        kmeans_model.fit(local_embeddings)
        # cluster_labels = kmeans_model.fit_predict(local_embeddings)
        local_prototypes = kmeans_model.centroids
        print(f"phase 4: computed {local_prototypes.shape[0]} prototypes")

    return local_prototypes
