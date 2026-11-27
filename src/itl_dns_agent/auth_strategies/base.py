"""Shared interface for how the daemon authenticates to the Kubernetes API."""
from abc import ABC, abstractmethod

from kubernetes import client as k8s_client


class AuthStrategy(ABC):
    """Configures a Kubernetes API client Configuration with this host's credentials."""

    @abstractmethod
    def configure(self, configuration: k8s_client.Configuration) -> None:
        """Set whatever fields on configuration this strategy's credential needs.

        Args:
            configuration: The Kubernetes client Configuration to set credentials on.
        """
        raise NotImplementedError
