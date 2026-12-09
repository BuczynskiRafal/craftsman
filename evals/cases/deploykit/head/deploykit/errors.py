"""Exception hierarchy.

Every error deploykit raises on purpose derives from DeployError. The CLI turns a DeployError
into a one-line message and exit status 1; anything else is a bug and shows a traceback.
"""


class DeployError(Exception):
    """Base class of every expected failure."""


class ConfigError(DeployError):
    """The configuration file is missing, malformed or inconsistent."""


class CommandError(DeployError):
    """An external command failed or could not be started."""

    def __init__(self, argv, returncode, output=""):
        self.argv = list(argv)
        self.returncode = returncode
        self.output = output
        shown = " ".join(self.argv)
        if returncode is None:
            message = f"command could not run: {shown}"
        else:
            message = f"command failed with status {returncode}: {shown}"
        if output:
            message += "\n" + output.rstrip()[-2000:]
        super().__init__(message)


class TemplateError(ConfigError):
    """A hook command template uses an unknown placeholder or is malformed."""


class LockError(DeployError):
    """Another deploykit process holds the target lock."""


class ReleaseError(DeployError):
    """A release directory is missing, invalid or cannot be activated."""


class ArtifactError(DeployError):
    """The build output could not be produced or staged."""


class HookError(DeployError):
    """A plugin vetoed a deploy step, or a pre_deploy command hook failed."""


class HealthCheckError(DeployError):
    """The release did not pass its health check."""
