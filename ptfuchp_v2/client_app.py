import torch
from flwr.app import Context, Message
from flwr.clientapp import ClientApp
from flwr.common import ArrayRecord, MetricRecord, RecordDict

from .models import ImageHashNet, TextHashNet
from .task import (
    train_fn, get_noniid_client_dataloader, compress, calculate_topK_mAP,
    load_checkpoint_if_exists, is_checkpoint_better, save_checkpoint, CHECKPOINT_DIR
)

app = ClientApp()

@app.train()
def client_train(msg: Message, context: Context):
    """
    Flower client training.
    Returns:

    """
    print("client_train is initiating")
    print(f"device: {torch.device('cuda:0' if torch.cuda.is_available() else 'cpu')}")

    # get config needed
    run_config_dict = context.run_config
    assert isinstance(run_config_dict, dict), f"run_config_dict should be a dict, got {type(run_config_dict)}"
    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")


    # get models from message and initialize
    print("getting models from message and initialize")
    arrays = msg.content["arrays"]
    combined_state_dict = arrays.to_torch_state_dict().copy()

    # device 2 models by pro-fix
    imgNet_G_state = {
        k.replace("imgNet_G.", ""): v
        for k, v in combined_state_dict.items()
        if k.startswith("imgNet_G.")
    }

    txtNet_G_state = {
        k.replace("txtNet_G.", ""): v
        for k, v in combined_state_dict.items()
        if k.startswith("txtNet_G.")
    }

    imgNet_G = ImageHashNet(y_dim=4096, bit=run_config_dict["bit"]).to(device)
    txtNet_G = TextHashNet(y_dim=1386, bit=run_config_dict["bit"]).to(device)
    imgNet_G.load_state_dict(imgNet_G_state)
    txtNet_G.load_state_dict(txtNet_G_state)

    # get prototype and check if it is None
    print("getting global prototypes")
    global_prototypes = msg.content["config"].get("global_prototypes", None)
    if global_prototypes is not None:
        # Reshape from flattened list back to (num_clusters, bit)
        global_prototypes = torch.tensor(global_prototypes).reshape(run_config_dict["num_clusters"], -1)


    # initialize projectors, reload from checkpoint or context
    projector_img = ImageHashNet(y_dim=4096, bit=run_config_dict["bit"]).to(device)
    projector_txt = TextHashNet(y_dim=1386, bit=run_config_dict["bit"]).to(device)

    partition_id = context.node_config["partition-id"]
    checkpoint_dir = f"{CHECKPOINT_DIR}/partition_{partition_id}"
    projector_checkpoint_mode = run_config_dict.get("projector_checkpoint", "state")

    # Initialize best_metrics
    best_metrics = {"mAP_i2t": 0.0, "mAP_t2i": 0.0}

    if projector_checkpoint_mode == "disk":
        # Try loading from best checkpoint on disk
        best_checkpoint = load_checkpoint_if_exists(checkpoint_dir, device, checkpoint_type="best")
        if best_checkpoint["exists"]:
            print(f"Client {context.node_id}: Loading best projectors from disk checkpoint")
            projector_img_state = {k.replace("imgNet_p.", ""): v for k, v in best_checkpoint["models"].items() if k.startswith("imgNet_p.")}
            projector_txt_state = {k.replace("txtNet_p.", ""): v for k, v in best_checkpoint["models"].items() if k.startswith("txtNet_p.")}
            projector_img.load_state_dict(projector_img_state)
            projector_txt.load_state_dict(projector_txt_state)
            best_metrics = best_checkpoint["metrics"]
        else:
            print(f"Client {context.node_id}: use desk mode, but No checkpoint found, initializing projectors")

    # Fall back to context.state (for "state" mode or when checkpoint doesn't exist)
    if projector_checkpoint_mode == "state" or (projector_checkpoint_mode == "disk" and not best_checkpoint.get("exists", False)):
        KEY_PROJECTOR_IMG = "projector_img"
        KEY_PROJECTOR_TXT = "project_txt"
        if KEY_PROJECTOR_IMG not in context.state:
            # First time, no need to load
            if projector_checkpoint_mode == "state":
                print(f"Client {context.node_id}: First round - initializing private projectors")
        else:
            print(f"Client {context.node_id}: Restoring private projectors from context.state")
            projector_img.load_state_dict(context.state[KEY_PROJECTOR_IMG].to_torch_state_dict())
            projector_txt.load_state_dict(context.state[KEY_PROJECTOR_TXT].to_torch_state_dict())

    print("client_train initiated\n"
          f"preparing dataloader for client {context.node_id}\n"
          f"the partition id is {context.node_config['partition-id']}\n")
    # Load all dataloaders at once to avoid redundant data loading
    dataloader_train, dataloader_query, dataloader_retrieval = get_noniid_client_dataloader(
        num_of_client=run_config_dict["num_of_client"],
        partition_id=context.node_config["partition-id"],
        dataset_path= (run_config_dict["data_dir"] + run_config_dict["datafile"] + "_features.npz"),
        batch_size=run_config_dict["batch_size"],
        alpha=run_config_dict["alpha"],
        seed=run_config_dict["seed"],
    )
    print("dataloader prepared")

    # Invoke training function and get result: local prototypes
    # the model params is not needed to be return, 'cause what we pass is a reference of these models
    # todo: make sure that i don't need to return params of the 4 models
    local_prototypes = train_fn(
        run_config_dict=run_config_dict,
        device=device,
        dataloader_train=dataloader_train,
        imgNet_g=imgNet_G,
        txtNet_g=txtNet_G,
        imgNet_p=projector_img,
        txtNet_p=projector_txt,
    )
    print("client train epoch finished")

    # === Evaluate PROJECTOR models after training ===
    print("Evaluating projector models...")
    # dataloader_query and dataloader_retrieval are already loaded above

    # Set projectors to eval mode
    projector_img.eval()
    projector_txt.eval()

    # Generate binary hash codes using projectors and calculate mAP
    query_img_codes, query_txt_codes, query_labels = compress(dataloader_query, projector_img, projector_txt, device)
    retrieval_img_codes, retrieval_txt_codes, retrieval_labels = compress(dataloader_retrieval, projector_img, projector_txt, device)

    mAP_i2t = calculate_topK_mAP(query_img_codes, retrieval_txt_codes, query_labels, retrieval_labels, topK=50)
    mAP_t2i = calculate_topK_mAP(query_txt_codes, retrieval_img_codes, query_labels, retrieval_labels, topK=50)
    projector_metrics = {"mAP_i2t": mAP_i2t, "mAP_t2i": mAP_t2i}

    print(f"Projector evaluation - I→T: {mAP_i2t:.4f}, T→I: {mAP_t2i:.4f}, Avg: {(mAP_i2t + mAP_t2i) / 2:.4f}")

    # Get current round from config
    server_round = context.run_config.get("current-round", 0)

    # Save best checkpoint if metrics improved
    if is_checkpoint_better(projector_metrics, best_metrics):
        print(f"Projector metrics improved! Saving best checkpoint...")
        save_checkpoint(
            models={"imgNet_p": projector_img, "txtNet_p": projector_txt},
            prototypes=local_prototypes,
            metrics=projector_metrics,
            checkpoint_dir=checkpoint_dir,
            round_num=server_round,
            checkpoint_type="best"
        )
        best_metrics = projector_metrics

    # Save current checkpoint (always, regardless of improvement)
    KEY_PROJECTOR_IMG = "projector_img"
    KEY_PROJECTOR_TXT = "project_txt"
    if projector_checkpoint_mode == "state":
        context.state[KEY_PROJECTOR_IMG] = ArrayRecord.from_torch_state_dict(projector_img.state_dict())
        context.state[KEY_PROJECTOR_TXT] = ArrayRecord.from_torch_state_dict(projector_txt.state_dict())
    elif projector_checkpoint_mode == "disk":
        save_checkpoint(
            models={"imgNet_p": projector_img, "txtNet_p": projector_txt},
            prototypes=local_prototypes,
            metrics=projector_metrics,
            checkpoint_dir=checkpoint_dir,
            round_num=server_round,
            checkpoint_type="current"
        )

    # TODO: reply to server
    # combine_state_dict
    combined_state_dict = {}
    combined_state_dict.update({f"imgNet_G.{k}": v for k, v in imgNet_G.state_dict().items()})
    combined_state_dict.update({f"txtNet_G.{k}": v for k, v in txtNet_G.state_dict().items()})

    # Create ArrayRecord for 2 models' parameters
    arrays = ArrayRecord.from_torch_state_dict(combined_state_dict)
    metrics = MetricRecord({
        "local_prototypes": local_prototypes.flatten().tolist(),  # metric can't send 2d nestd lists, so have to flatten it
        "num-examples": len(dataloader_train.dataset),
    })

    # todo: 返回一个partition id给server用
    content = RecordDict({
        "arrays": arrays,
        "metrics": metrics,
    })

    return Message(content=content, reply_to=msg)


# evaluate global models on client's dataset
@app.evaluate()
def client_evaluate(msg: Message, context: Context) -> Message:
    """Evaluate the model using query and retrieval datasets."""
    print("client_evaluate called")

    # Get config and device
    run_config_dict = context.run_config
    assert isinstance(run_config_dict, dict), f"run_config_dict should be a dict, got {type(run_config_dict)}"
    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    print(f"evaluate device: {device}")

    # Load models from message
    arrays = msg.content["arrays"]
    combined_state_dict = arrays.to_torch_state_dict().copy()

    # Extract model parameters
    imgNet_G_state = {
        k.replace("imgNet_G.", ""): v
        for k, v in combined_state_dict.items()
        if k.startswith("imgNet_G.")
    }
    txtNet_G_state = {
        k.replace("txtNet_G.", ""): v
        for k, v in combined_state_dict.items()
        if k.startswith("txtNet_G.")
    }

    # Initialize models
    imgNet_G = ImageHashNet(y_dim=4096, bit=run_config_dict["bit"]).to(device)
    txtNet_G = TextHashNet(y_dim=1386, bit=run_config_dict["bit"]).to(device)
    imgNet_G.load_state_dict(imgNet_G_state)
    txtNet_G.load_state_dict(txtNet_G_state)

    # Set models to eval mode
    imgNet_G.eval()
    txtNet_G.eval()

    # Get query and retrieval dataloaders
    print(f"Preparing evaluation dataloaders for client {context.node_id}")
    _, dataloader_query, dataloader_retrieval = get_noniid_client_dataloader(
        num_of_client=run_config_dict["num_of_client"],
        partition_id=context.node_config["partition-id"],
        dataset_path=(run_config_dict["data_dir"] + run_config_dict["datafile"] + "_features.npz"),
        batch_size=run_config_dict["batch_size"],
        alpha=run_config_dict["alpha"],
        seed=run_config_dict["seed"],
    )

    # Generate binary hash codes
    print("Generating binary hash codes...")
    query_img_codes, query_txt_codes, query_labels = compress(
        dataloader_query, imgNet_G, txtNet_G, device
    )
    retrieval_img_codes, retrieval_txt_codes, retrieval_labels = compress(
        dataloader_retrieval, imgNet_G, txtNet_G, device
    )

    # Calculate mAP@50 for Image→Text and Text→Image
    print("Calculating mAP@50...")
    topK = 50

    # Image→Text: query by image, retrieve from text database
    mAP_i2t = calculate_topK_mAP(
        binary_query=query_img_codes,
        binary_retrieval=retrieval_txt_codes,
        label_query=query_labels,
        label_retrieval=retrieval_labels,
        topK=topK
    )

    # Text→Image: query by text, retrieve from image database
    mAP_t2i = calculate_topK_mAP(
        binary_query=query_txt_codes,
        binary_retrieval=retrieval_img_codes,
        label_query=query_labels,
        label_retrieval=retrieval_labels,
        topK=topK
    )

    # Average mAP
    avg_map = (mAP_i2t + mAP_t2i) / 2.0

    print(f"Evaluation results - I→T: {mAP_i2t:.4f}, T→I: {mAP_t2i:.4f}, Avg: {avg_map:.4f}")

    # Return metrics
    metrics = MetricRecord({
        "mAP_i2t": float(mAP_i2t),
        "mAP_t2i": float(mAP_t2i),
        "avg_map": float(avg_map),
        "num-examples": len(dataloader_query.dataset),
        "partition_id": context.node_config["partition-id"],  # Identify client for wandb logging
    })

    content = RecordDict({
        "metrics": metrics,
    })

    return Message(content=content, reply_to=msg)
