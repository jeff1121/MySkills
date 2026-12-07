"""
commands 模組初始化
"""

from .cluster_scripts import (
    CLUSTER_STEPS,
    get_check_cluster_status_script,
    get_generate_join_command_script,
    get_install_calico_script,
    get_install_metallb_script,
    get_kubeadm_init_script,
    get_master_join_script,
    get_worker_join_script,
)
from .install_scripts import (
    PREREQUISITE_STEPS,
    get_configure_sysctl_script,
    get_disable_swap_script,
    get_full_prerequisites_script,
    get_load_kernel_modules_script,
)
from .package_scripts import (
    PACKAGE_STEPS,
    get_full_package_install_script,
    get_install_containerd_script,
    get_install_kubernetes_packages_script,
)

__all__ = [
    "CLUSTER_STEPS",
    "PACKAGE_STEPS",
    "PREREQUISITE_STEPS",
    "get_check_cluster_status_script",
    "get_configure_sysctl_script",
    # install_scripts
    "get_disable_swap_script",
    "get_full_package_install_script",
    "get_full_prerequisites_script",
    "get_generate_join_command_script",
    "get_install_calico_script",
    # package_scripts
    "get_install_containerd_script",
    "get_install_kubernetes_packages_script",
    "get_install_metallb_script",
    # cluster_scripts
    "get_kubeadm_init_script",
    "get_load_kernel_modules_script",
    "get_master_join_script",
    "get_worker_join_script",
]
