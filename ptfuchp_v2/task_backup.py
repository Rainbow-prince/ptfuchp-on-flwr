# import math
# from typing import Dict, Any, List
#
# import numpy as np
# import torch
# import torch.nn as nn
# import torch.nn.functional as F
# from datasets import Dataset as HF_dataset
# from datasets.table import Table
# from fast_pytorch_kmeans import KMeans
# from flwr_datasets.partitioner import DirichletPartitioner
# from torch.utils.data import DataLoader as TorchDataLoader
#
# # Global variable for caching the partitioner
# # Created once and reused across all clients in simulation mode
# PARTITIONER = None
#
#
# def train(
#         imgNet: nn.Module,
#         txtNet: nn.Module,
#         projector_img: nn.Module,
#         projector_txt: nn.Module,
#         dataloader: torch.utils.data.DataLoader,
#         global_prototypes: list,
#         config: Dict[str, Any],
#         device: torch.device,
# ):
#     """Execute 4-phase training process for a client.
#
#     Phase 1:
#         train `projector_img` and `projector_txt` with knowledge distillation from global models
#         `imgNet` and `txtNet` are teachers
#         `projector_img` and `projector_txt` are students
#
#     Phase 2:
#         Train `imgNet` and `txtNet` with prototype alignment
#
#     Phase 3:
#         Fine-tune `txtNet` only (frozen `imgNet`)
#
#     Phase 4:
#         Compute local prototypes via K-Means
#
#     Args:
#         config: from pyproject.toml, a dict
#         device: accelerator
#         dataloader:
#         imgNet: Global image hashing model. Participating in server-side model aggregation and distribution
#         txtNet: Global text hashing model. Participating in server-side model aggregation and distribution
#         projector_img: Private image hashing model(Projector). Generate Prototypes
#         projector_txt: Private text hashing model(Projector). Generate Prototypes
#
#     Returns:
#
#     """
#     # get config
#     local_epochs = config["local_epochs"]
#     local_epochs_private = config["local_epochs_private"]
#
#     # use gpu if there is
#     imgNet.to(device)
#     txtNet.to(device)
#     projector_img.to(device)
#     projector_txt.to(device)
#
#     #######################################################
#     # PHASE 1: Teacher and Student 👩🏻‍🏫 & 👨🏻‍🎓
#     # 1. Base Contrastive Loss
#     # 2. Cluster Contrastive Loss
#     # 3. Knowledge Distillation Loss
#     #######################################################
#
#     teacher_img = imgNet
#     teacher_txt = txtNet
#     student_img = projector_img
#     student_txt = projector_txt
#
#     teacher_img.eval()
#     teacher_img.requires_grad_(False)
#     teacher_txt.eval()
#     teacher_txt.requires_grad_(False)
#
#     # set student models as train mode
#     student_img.train()
#     student_txt.train()
#
#     # optimizer： fix adam
#     student_img_optimizer = torch.optim.Adam(student_img.parameters(), lr=config["learning_rate_img_private"])
#     student_txt_optimizer = torch.optim.Adam(student_txt.parameters(), lr=config["learning_rate_txt_private"])
#
#     # for phase 1 loss
#     memory_size = max(4096, len(dataloader.dataset) * 4)
#     nceAverage = NCEAverage(
#         inputSize=bit,
#         outputSize=len(dataloader),
#         K=config["K"],
#         T=config["T"],
#         momentum=config["momentum"],
#         use_softmax=True,
#         device=device
#     )
#
#     print("ready to get into training epoch")
#     for epoch in range(local_epochs_private):
#         for batch_idx, (images_Fs, texts_Fs, labels, indices) in enumerate(dataloader):
#             pass
#             images = images_Fs.to(device)
#             texts = texts_Fs.to(device)
#             # labels = labels.to(device)
#
#             hash_code_img_teacher = teacher_img(images)
#             hash_code_txt_teacher = teacher_txt(texts)
#             hidden_layer_output_img_student, hash_code_img_student = student_img(images)
#             hidden_layer_output_txt_student, hash_code_txt_student = student_txt(texts)
#
#             out_l, out_ab =nceAverage(
#                 l = hash_code_img_student,
#                 ab = hash_code_txt_student,
#                 y = indices,
#                 epoch = local_epochs_private
#             )
#
#
#
#
# def split_client_partition_to_train_query_and_retrieval(
#         client_partition: HF_dataset,
#         query_ratio: float = 0.1,
#         train_ratio: float = 0.25,
#         shuffle_seed: int | None = None
# ) -> tuple[HF_dataset, HF_dataset, HF_dataset]:
#     """
#     Split a client's partition into train/query/retrieval sets (ORIGINAL DESIGN).
#
#     **Important**: This follows the original PT-FUCH-P design where retrieval includes train data.
#     - query: [0, query_size)
#     - train: [query_size, query_size + train_size)
#     - retrieval: [query_size, total_size) -> INCLUDES train data
#
#     Each client independently shuffles and splits their data, ensuring:
#     - Different clients have different data order (when shuffle_seed differs)
#     - Within each client: train, query, retrieval are similar (non-IID preserved)
#     - Across clients: data distributions differ (non-IID across clients)
#
#     Args:
#         client_partition: The client's data partition
#         query_ratio: Proportion for query set (default 0.1 = 10%)
#         train_ratio: Proportion for training set (default 0.25 = 25%)
#         shuffle_seed: Random seed for shuffling (use client_id for diversity)
#
#     Returns:
#         Tuple of (train_set, query_set, retrieval_set) as HuggingFace Datasets
#     """
#     # Client-independent shuffle
#     if shuffle_seed is not None:
#         client_partition = client_partition.shuffle(seed=shuffle_seed)
#
#     total_size = len(client_partition)
#     query_size = int(total_size * query_ratio)
#     train_size = int(total_size * train_ratio)
#
#     # Sequential split: query -> train -> retrieval
#     query_set = client_partition.select(range(0, query_size))
#     train_set = client_partition.select(range(query_size, query_size + train_size))
#     retrieval_set = client_partition.select(range(query_size, total_size))  # Original: includes train data
#
#     return train_set, query_set, retrieval_set
#
#
# # def get_pseudo_labels(number_of_client: int, images_feat: torch.Tensor) -> torch.Tensor:
# #     """Generate pseudo labels for data partitioning using K-Means clustering.
# #
# #     Clusters image features into `number_of_client` groups. This is used to simulate
# #     non-IID data distribution across clients for federated learning. The returned integer
# #     labels are compatible with HuggingFace Datasets and DirichletPartitioner.
# #
# #     Args:
# #         number_of_client: Number of clusters (clients). Note: this typically
# #             differs from the actual number of semantic classes in the dataset.
# #         images_feat: Image feature tensor of shape (n_samples, feature_dim).
# #
# #     Returns:
# #         Integer labels of shape (n_samples,).
# #         Values range from 0 to number_of_client-1, representing the cluster assignment
# #         for each sample. These are used as "pseudo labels" for non-IID data partitioning.
# #
# #     Example:
# #         >>> features = torch.randn(100, 4096)  # 100 samples, 4096-dim features
# #         >>> labels = get_pseudo_labels(5, features)  # Cluster into 5 groups
# #         >>> labels.shape
# #         torch.Size([100])
# #     """
# #     clustering_model = KMeans(n_clusters=number_of_client)
# #     cluster_labels = clustering_model.fit_predict(images_feat)
# #     # return F.one_hot(cluster_labels, number_of_client)
# #     return cluster_labels
#
#
# def get_client_dataloaders(
#         number_of_client: int,
#         client_id: int,
#         dataset_path: str,
#         batch_size: int = 256,
#         alpha: float = 0.1,
#         query_ratio: float = 0.1,
#         train_ratio: float = 0.25,
#         seed: int = 1024
# ) -> tuple[object, object, object]:
#     """
#     Convenience function to get a client's train/query/retrieval DataLoaders.
#
#     This is the top-level function that combines all steps:
#     1. Prepare federated dataset (first call only)
#     2. Get client's partition using Dirichlet partitioning
#     3. Split partition locally into train/query/retrieval
#     4. Create PyTorch DataLoaders
#
#     Args:
#         number_of_client: Total number of clients
#         client_id: ID of the client
#         dataset_path: Path to NPZ dataset file
#         batch_size: Batch size for DataLoaders
#         alpha: Dirichlet parameter (lower = more non-IID)
#         query_ratio: Query set proportion (default 0.1)
#         train_ratio: Training set proportion (default 0.25)
#         seed: Random seed for reproducibility
#
#     Returns:
#         Tuple of (train_loader, query_loader, retrieval_loader)
#     """
#
#     global PARTITIONER
#
#     if PARTITIONER is None:
#         # load the data
#         npz = np.load(dataset_path)
#         dataset = HF_dataset.from_dict({
#             "images": npz["images"],
#             "text": npz["tags"],
#             "labels": npz["labels"]
#         })
#         # add pseudo labels for the entire datasets
#         # pseudo_labels = get_pseudo_labels(number_of_client, torch.Tensor(dataset["images"]))
#         clustering_model = KMeans(n_clusters=number_of_client)
#         pseudo_labels = clustering_model.fit_predict(torch.Tensor(dataset["images"]))
#
#         dataset = dataset.add_column("pseudo_labels", pseudo_labels.numpy())
#         # create a partitioner
#         PARTITIONER = DirichletPartitioner(
#             num_partitions=number_of_client,
#             partition_by="pseudo_labels",
#             alpha=alpha,
#             seed=seed
#         )
#         # set the dataset for partitioner
#         PARTITIONER.dataset = dataset
#
#     # Get client's partition, globally one time
#     client_partition = PARTITIONER.load_partition(client_id)
#
#     # Split partition locally (use client_id as shuffle_seed for diversity)
#     train_set, query_set, retrieval_set = split_client_partition_to_train_query_and_retrieval(
#         client_partition, query_ratio, train_ratio, shuffle_seed=seed
#     )
#
#     class IndexedDataset(HF_dataset):
#         def __init__(self, hf_dataset):
#             self.hf_dataset = hf_dataset
#
#         def __len__(self):
#             return len(self.hf_dataset)
#
#         def __getitem__(self, idx):
#             item = self.hf_dataset[idx]
#             images = item["images"]
#             text = item["texts"]
#             label = item["labels"]
#
#             return images, text, label, idx
#
#
#     # Create DataLoaders using PyTorch DataLoader
#     train_loader = TorchDataLoader(IndexedDataset(train_set), batch_size=batch_size, shuffle=True)
#     query_loader = TorchDataLoader(query_set, batch_size=batch_size, shuffle=False)
#     retrieval_loader = TorchDataLoader(retrieval_set, batch_size=batch_size, shuffle=False)
#
#     return train_loader, query_loader, retrieval_loader
#
#
# # def get_client_Noniid_partition(
# #         number_of_client: int,
# #         client_id: int,
# #         dataset_path: str,
# #         alpha: float = 0.1,
# #         seed: int = 1024
# # ) -> HF_dataset:
# #     global PARTITIONER
# #
# #     if PARTITIONER is None:
# #         # load the data
# #         npz = np.load(dataset_path)
# #         dataset = HF_dataset.from_dict({
# #             "images": npz["images"],
# #             "text": npz["tags"],
# #             "labels": npz["labels"]
# #         })
# #         # add pseudo labels for the entire datasets
# #         pseudo_labels = get_pseudo_labels(number_of_client, torch.Tensor(dataset["images"]))
# #         dataset = dataset.add_column("pseudo_labels", pseudo_labels.numpy())
# #         # create a partitioner
# #         PARTITIONER = DirichletPartitioner(
# #             num_partitions=number_of_client,
# #             partition_by="pseudo_labels",
# #             alpha=alpha,
# #             seed=seed
# #         )
# #         # set the dataset for partitioner
# #         PARTITIONER.dataset = dataset
# #
# #     return PARTITIONER.load_partition(client_id)
#
#
#
