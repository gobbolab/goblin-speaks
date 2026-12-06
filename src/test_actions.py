"""What a component offers the test screen. Plain Python, so components need no TUI library."""
from dataclasses import dataclass
from typing import Callable


@dataclass
class Action:
    """One entry in the test screen's action list.

    func runs in a background thread and may print; the output appears in the log pane.
    stoppable: func(stop) runs until stop.is_set(); pressing Enter again or Esc sets it.
    interactive: func reads the keyboard itself (input()); the screen is suspended while it runs.
    """
    label: str
    func: Callable
    stoppable: bool = False
    interactive: bool = False


def actions_for(component):
    """The component's own test_actions(), or its plain test() as one interactive entry."""
    own = getattr(component, 'test_actions', None)
    if own is not None:
        return list(own())
    if callable(getattr(component, 'test', None)):
        return [Action("Run test", component.test, interactive=True)]
    return []


def status_of(component):
    """One short line of live state, or '' when the component has none."""
    status = getattr(component, 'status', None)
    if status is None:
        return ''
    try:
        return str(status())
    except Exception as error:
        return f"status unavailable: {error}"
