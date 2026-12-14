"""Deploy verification: is the service up, does it have only the access it needs, does it talk only to
allowed hosts, and is there a secret in the repository or the image?"""

from deploy_check.egress import AllowList, BlockedOutbound, EgressReport, OutboundGuard, check_proxy_log
from deploy_check.image import check_dockerfile, scan_image_tar
from deploy_check.permissions import ApiCallRecorder, PolicyReport, analyse_policy
from deploy_check.secrets import Finding, scan_repo, scan_text, shannon_entropy
from deploy_check.smoke import SmokeResult, run_smoke

__all__ = [
    "AllowList",
    "ApiCallRecorder",
    "BlockedOutbound",
    "EgressReport",
    "Finding",
    "OutboundGuard",
    "PolicyReport",
    "SmokeResult",
    "analyse_policy",
    "check_dockerfile",
    "check_proxy_log",
    "run_smoke",
    "scan_image_tar",
    "scan_repo",
    "scan_text",
    "shannon_entropy",
]
