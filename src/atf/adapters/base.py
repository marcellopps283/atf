from abc import ABC, abstractmethod
from ..core.models import ThreadBundle

class BaseAdapter(ABC):
    @classmethod
    @abstractmethod
    def to_atf(cls, session_dir: str, output_atf_path: str, workspace_root: str, **kwargs) -> str:
        """
        Converts native agent session logs to an ATF bundle.
        Returns the path of the generated .atf bundle.
        """
        pass

    @classmethod
    @abstractmethod
    def from_atf(cls, bundle_path: str, output_dir: str, **kwargs) -> str:
        """
        Exports an ATF bundle back to the native agent session format.
        Returns the path of the exported session log directory or entrypoint file.
        """
        pass
