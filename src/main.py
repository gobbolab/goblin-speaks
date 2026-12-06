import signal
import typer
import sys
import service
from version import __version__
from update import perform_update
from terminal_helper import print_logo

# The hardware libraries are imported inside the commands that need them, so that
# update, start and stop still work when a build cannot load them.

app = typer.Typer(help="Goblin Speaks fortune teller software")

def _exit_on_signals():
    """Turn SIGTERM and SIGHUP (tmux kill-session, a closed SSH window) into a normal exit, so motors are released."""
    def _raise(signum, frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, _raise)
    signal.signal(signal.SIGHUP, _raise)

@app.command()
def run():
    _exit_on_signals()
    player = load_player()
    if not player.activators:
        print("No activators configured. Shutting down...")
        player.shutdown()
        sys.exit(1)
    print("Ready. Waiting for activation...")
    try:
        signal.pause()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        player.shutdown()

@app.command()
def menu(plain: bool = typer.Option(False, "--plain", help="Use the numbered text menu instead of the full-screen one.")):
    """Test components and play sequences."""
    _exit_on_signals()
    player = load_player()
    try:
        _run_menu(player, plain)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        player.shutdown()
    sys.exit(0)

def _run_menu(player, plain):
    # the full-screen menu needs a real terminal; pipes and a missing library get the numbered one
    if not plain and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            from tui import TestApp
        except ImportError as error:
            print(f"Full-screen menu unavailable ({error}); using the numbered menu.")
        else:
            TestApp(player, __version__).run()
            return
    from sequence import SequenceTestMenu
    SequenceTestMenu(player).run()

@app.command()
def start():
    """
    Starts the machine in its background tmux session.
    """
    service.start()

@app.command()
def stop():
    """
    Stops the machine's background tmux session.
    """
    service.stop()

@app.command()
def update():
    """
    Pulls the latest release of Goblin Speaks and runs the installer.
    """
    perform_update()

@app.command()
def plugin(component_type: str, name: str):
    """Create a new plugin skeleton file. Usage: goblin-speaks plugin dispenser my_dispenser"""
    from plugin import create_plugin
    try:
        create_plugin(component_type, name)
    except (ValueError, FileExistsError) as e:
        print(e)
        sys.exit(1)

def load_player():
    from audio import AudioPlayer
    from sequence import SequencePlayer
    from component_factory import ComponentFactory
    from activator import ActivatorFactory
    activators = ActivatorFactory.create_all()
    components = ComponentFactory.create_all()
    components['audio'] = AudioPlayer()
    return SequencePlayer(components, activators)

if __name__ == "__main__":
    print_logo(__version__)
    app()