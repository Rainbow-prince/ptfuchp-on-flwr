import os
import torch
import wandb
from flwr.app import Context, ArrayRecord
from flwr.serverapp import Grid, ServerApp

from .models import ImageHashNet, TextHashNet
from .strategy import PTFUCH_FedAvgStrategy
from .task import CHECKPOINT_DIR, create_partition_files_for_flickr, load_checkpoint_if_exists

print("server imports completed")

app = ServerApp()
SERVER_CHECKPOINT_DIR = os.path.join(CHECKPOINT_DIR, "server")


# os.environ["CUDA_VISIBLE_DEVICES"] = ""
@app.main()
def main(grid: Grid, context: Context) -> None:
    """Main entry point for the ServerApp."""
    # Initialize wandb for experiment tracking
    wandb.init(
        project="ptfuchp",
        config=dict(context.run_config),
        name=f"r{context.run_config['num_of_server_rounds']}_c{context.run_config['num_of_client']}",
        reinit=True
    )
    print("✓ WandB initialized")

    print("server main is running...")
    print(f"device: {torch.device('cuda:0' if torch.cuda.is_available() else 'cpu')}")

    # Create partition files BEFORE training starts (server-side, runs once)
    need_perform_partition = False
    if need_perform_partition:
        dataset_path = context.run_config["data_dir"] + context.run_config["datafile"] + "_features.npz"
        create_partition_files_for_flickr(
            num_of_partition=context.run_config["num_of_client"],
            dataset_path=dataset_path,
            alpha=0.1,  # Could also be from config
            seed=context.run_config["seed"]
        )

    # Read run config
    bit = context.run_config["bit"]

    # Try loading from checkpoint first
    checkpoint = load_checkpoint_if_exists(SERVER_CHECKPOINT_DIR, device=None, checkpoint_type="best")

    if checkpoint["exists"]:
        print("\n✓ Server: Loading global models from checkpoint...")
        # The checkpoint contains ArrayRecord with global models
        initial_arrays_2models = checkpoint["models"]  # This is an ArrayRecord
        print(f"  Loaded global models from checkpoint")
    else:
        print("\n✓ Server: No checkpoint found, initializing new models...")
        # Load global model (new initialization)
        imgNet_G = ImageHashNet(y_dim=4096, bit=bit)
        txtNet_G = TextHashNet(y_dim=1386, bit=bit)

        combined_state_dict = {}
        combined_state_dict.update({f"imgNet_G.{k}": v for k, v in imgNet_G.state_dict().items()})
        combined_state_dict.update({f"txtNet_G.{k}": v for k, v in txtNet_G.state_dict().items()})

        initial_arrays_2models = ArrayRecord(combined_state_dict)

    ptfuch_strategy = PTFUCH_FedAvgStrategy(
        fraction_train=context.run_config["fraction_train"],
        fraction_evaluate=context.run_config["fraction_evaluate"],
        min_train_nodes=context.run_config["min_train_nodes"],
        min_evaluate_nodes=context.run_config["min_evaluate_nodes"],
        min_available_nodes=context.run_config["num_of_client"],
        num_clusters=context.run_config["num_clusters"],
    )

    result = ptfuch_strategy.start(
        grid=grid,
        initial_arrays=initial_arrays_2models,
        num_rounds=context.run_config["num_of_server_rounds"]
    )

    # Best model is already saved in checkpoints/server/models_best.pt via checkpoint system

    # Close wandb run
    wandb.finish()
    print("✓ WandB finished")
