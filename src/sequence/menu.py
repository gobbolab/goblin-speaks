from .player import SequencePlayer
from audio import AudioPlayer
from animatronic.base import Animatronic
from dispenser.base import Dispenser
from activator.base import Activator


class SequenceTestMenu:
    def __init__(self, player: SequencePlayer):
        self.player = player

    def run(self):
        while True:
            menu_options = self._build_menu()

            print("\nMenu:")
            for key, (description, _) in menu_options.items():
                print(f"{key}. {description}")

            try:
                choice = input("Enter your choice: ")
            except EOFError:
                print("\nExiting...")
                break

            if choice == "0":
                print("Exiting...")
                break

            selected = menu_options.get(choice)
            if selected:
                _, func = selected
                try:
                    func()
                except KeyboardInterrupt:
                    print("\nInterrupted.")
                except Exception as error:     # a failing component must not end the session
                    print(f"Error: {type(error).__name__}: {error}")
            else:
                print("Invalid input.")

    def _build_menu(self):
        options = {}
        key_num = 1

        for name in self.player.sequence_names:
            options[str(key_num)] = (
                f"Play Sequence ({name})",
                lambda n=name: self.player.play(n)
            )
            key_num += 1

        for name, component in self.player.components.items():
            if isinstance(component, Animatronic):
                options[str(key_num)] = (
                    f"Test Animatronic ({name})",
                    component.test
                )
                key_num += 1

            elif isinstance(component, Dispenser):
                options[str(key_num)] = (
                    f"Test Dispenser ({name})",
                    component.test
                )
                key_num += 1

            elif isinstance(component, AudioPlayer):
                options[str(key_num)] = (
                    f"Test Audio ({name})",
                    component.test
                )
                key_num += 1

            elif isinstance(component, Activator):
                def _test_activator(c=component):
                    print("Testing activator... waiting for trigger.")
                    def _callback():
                        print("\n*** Activator triggered successfully! ***\n")
                    c.start(_callback)

                options[str(key_num)] = (
                    f"Test Activator ({name})",
                    _test_activator
                )
                key_num += 1

        options["0"] = ("Exit", None)
        return options
