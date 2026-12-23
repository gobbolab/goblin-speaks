import inspect
import threading
import time
from config import Config


STOP_WAIT_S = 2.0       # how long shutdown lets a running sequence reach the end of its current step


class SequencePlayer:
    def __init__(self, components: dict, activators: list = None, plays=None, audio=None):
        self.components = components
        self.audio = audio              # the sound player: a core part of the machine, used by `sound:` steps
        self.plays = plays              # a PlayLog, or None to count nothing
        config = Config()
        self._sequences = config.get('sequences', {})
        self._running = None            # the sequence being played: only one runs at a time
        self._running_lock = threading.Lock()
        self._halt = threading.Event()  # set by shutdown: no further steps start
        self._interrupt = threading.Event()     # set by stop_current() and shutdown: the running sequence ends early
        self.activators = []
        for activator, sequence_name in (activators or []):
            if sequence_name not in self._sequences:
                raise ValueError(
                    f"Activator references unknown sequence '{sequence_name}'. "
                    f"Available: {self.sequence_names}"
                )
            source = getattr(activator, 'name', None) or sequence_name
            activator.start(lambda sn=sequence_name, src=source: self._triggered(sn, src))
            self.activators.append(activator)

    @property
    def running(self):
        """Name of the sequence being played right now, or None."""
        return self._running

    @property
    def sequence_names(self):
        return list(self._sequences.keys())

    def status(self):
        """One line for the menu: how many plays so far."""
        return self.plays.status_text() if self.plays is not None else ""

    def _triggered(self, sequence_name, source="activator"):
        """An activator fired. A failing sequence must be reported, not kill the activator's thread."""
        try:
            self.play(sequence_name, source)
        except Exception as error:
            print(f"Sequence '{sequence_name}' failed: {type(error).__name__}: {error}")

    def play(self, sequence_name, source="menu"):
        # The sequences share the motors, servos and speaker, so a second trigger must wait for the next time.
        with self._running_lock:
            if self._running is not None:
                if self._running == sequence_name:
                    print(f"Sequence '{sequence_name}' already playing, ignoring trigger.")
                else:
                    print(f"Sequence '{self._running}' is playing, ignoring the trigger for '{sequence_name}'.")
                if self.plays is not None:
                    self.plays.ignored(sequence_name, source)
                return
            self._running = sequence_name

        self._interrupt.clear()
        if self._halt.is_set():
            self._interrupt.set()
        play_id = self.plays.start(sequence_name, source) if self.plays is not None else None
        status = "error"
        try:
            status = self._run(sequence_name)
        finally:
            if self.plays is not None:
                self.plays.finish(play_id, status)
            with self._running_lock:
                self._running = None

    def _run(self, sequence_name):
        sequence = self._get_sequence(sequence_name)
        self._check(sequence)       # a typo anywhere fails before anything moves
        if self._interrupt.is_set():
            return "stopped"

        print(f"Starting sequence '{sequence_name}'...")
        outputs = {}
        for i, step in enumerate(sequence):
            self._run_step(step, outputs, str(i + 1))
        if self._interrupt.is_set():
            print(f"Sequence '{sequence_name}' stopped early: {'shutting down' if self._halt.is_set() else 'stopped'}.")
            return "stopped"
        print(f"Sequence '{sequence_name}' finished.")
        return "finished"

    def stop_current(self):
        """End the sequence that is playing, or the draft being tried, after the step it is in (a delay ends at once)."""
        self._interrupt.set()

    def run_steps(self, steps, label="draft"):
        """Run a list of steps that is not one of the configured sequences, such as one being edited. It is checked
        first, like any sequence, and is not counted in the play log. Returns "finished" or "stopped"."""
        self._check(steps)
        with self._running_lock:            # the motors and the speaker are shared, so a trigger waits for the next time
            if self._running is not None:
                raise ValueError(f"The sequence '{self._running}' is playing. Wait for it to end.")
            self._running = label
        try:
            self._interrupt.clear()
            if self._halt.is_set():
                return "stopped"
            print(f"Running the {label}...")
            outputs = {}
            for i, step in enumerate(steps):
                self._run_step(step, outputs, str(i + 1))
            return "stopped" if self._interrupt.is_set() else "finished"
        finally:
            with self._running_lock:
                self._running = None

    def _check(self, steps, prefix="", available=frozenset()):
        """Check every step, including those inside parallel groups, before running any: the components and
        actions exist, and every $reference names an output that an earlier step makes.
        Returns the names of the outputs that exist after these steps."""
        available = set(available)
        for i, step in enumerate(steps):
            available |= self._check_step(step, f"{prefix}{i + 1}", available)
        return available

    def _check_step(self, step, label, available):
        if not isinstance(step, dict):
            raise ValueError(f"Sequence step {label} must be a map of fields, got {step!r}")
        self._check_references(step.get('delay'), label, available)
        if 'parallel' in step:
            branches = step['parallel']
            if not isinstance(branches, list) or not branches:
                raise ValueError(f"Sequence step {label}: 'parallel' needs a list of steps")
            produced = set()
            for i, branch in enumerate(branches):       # the steps of a group cannot use each other's outputs
                produced |= self._check_step(branch, f"{label}.{i + 1}", available)
            return produced
        if 'sound' in step:
            self._check_sound(step, label, available)
            output = step.get('output')
            return {output} if output else set()
        component_name = step.get('component')
        component = self._get_component(label, component_name)
        self._validate_action(label, component, component_name, step.get('action'))
        args = step.get('args', {})
        if not isinstance(args, dict):
            raise ValueError(f"Sequence step {label}: 'args' must be a map of names to values, got {args!r}")
        self._check_arguments(label, component_name, step['action'], getattr(component, step['action']), args)
        self._check_references(args, label, available)
        output = step.get('output')
        return {output} if output else set()

    SOUND_KEYS = {'sound', 'block', 'output', 'delay'}

    def _check_sound(self, step, label, available):
        """A `sound:` step: a bank, 'bank/file', or a list of them to play one after another."""
        extra = [key for key in step if key not in self.SOUND_KEYS]
        if extra:
            raise ValueError(f"Sequence step {label}: a sound step takes sound, block, output and delay, not "
                             f"'{extra[0]}'")
        if self.audio is None:
            raise ValueError(f"Sequence step {label}: there is no audio player, so it cannot play a sound")
        value = step['sound']
        items = value if isinstance(value, list) else [value]
        if not items or not all(isinstance(item, str) and item.strip() for item in items):
            raise ValueError(f"Sequence step {label}: 'sound' must be a sound bank like fortune, one sound like "
                             "fortune/greeting, or a list of them")
        if not isinstance(step.get('block', False), bool):
            raise ValueError(f"Sequence step {label}: 'block' must be true or false")
        self._check_references(value, label, available)

    @staticmethod
    def _check_arguments(label, component_name, action_name, method, args):
        """The names in 'args' are ones the action takes, and the ones it cannot do without are given."""
        try:
            parameters = inspect.signature(method).parameters
        except (TypeError, ValueError):         # something that cannot be inspected: find out when it runs
            return
        named = {name: p for name, p in parameters.items()
                 if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)}
        takes_any = any(p.kind is p.VAR_KEYWORD for p in parameters.values())
        unknown = [name for name in args if name not in named]
        if unknown and not takes_any:
            raise ValueError(f"Sequence step {label}: {component_name}.{action_name} has no argument "
                             f"'{unknown[0]}'. It takes: {', '.join(named) or 'no arguments'}")
        missing = [name for name, p in named.items() if p.default is p.empty and name not in args]
        if missing:
            raise ValueError(f"Sequence step {label}: {component_name}.{action_name} needs "
                             f"'{missing[0]}' in its args")

    def _check_references(self, value, label, available):
        if isinstance(value, str) and value.startswith('$'):
            name = value[1:].split('.')[0]
            if name not in available:
                raise ValueError(
                    f"Sequence step {label}: '{value}' uses the output '{name}', which no earlier step makes "
                    f"(steps running side by side cannot use each other's outputs). "
                    f"Available here: {sorted(available)}")
        elif isinstance(value, list):
            for item in value:
                self._check_references(item, label, available)
        elif isinstance(value, dict):
            for item in value.values():
                self._check_references(item, label, available)

    def _run_step(self, step, outputs, label):
        if self._interrupt.is_set() or not self._wait(step, outputs, label):
            return
        if 'parallel' in step:
            self._run_parallel(step['parallel'], outputs, label)
            return

        if 'sound' in step:
            self._play_sound(step, outputs, label)
            return
        component_name = step.get('component')
        action_name = step.get('action')
        component = self._get_component(label, component_name)
        resolved_args = self._resolve_args(step.get('args', {}), outputs)

        print(f"  Step {label}: {component_name}.{action_name}({resolved_args})")
        result = getattr(component, action_name)(**resolved_args)

        output_name = step.get('output')
        if output_name:
            outputs[output_name] = result

    def _play_sound(self, step, outputs, label):
        value = self._resolve_value(step['sound'], outputs)
        block = bool(step.get('block', False))
        print(f"  Step {label}: sound {value}")
        if isinstance(value, list):
            result = self.audio.play_sequence(value, block=block)
        else:
            from audio.audio_player import split_ref
            bank, file_name = split_ref(value)
            result = self.audio.play(bank, file_name, block=block)
        if step.get('output'):
            outputs[step['output']] = result

    def _wait(self, step, outputs, label):
        """Hold the step back for its 'delay' seconds: a number, a $reference, or a list of those added together
        (for example ["$fortune.ends.pre", 0.5]). False if shutdown came first."""
        if 'delay' not in step:
            return True
        delay = self._resolve_value(step['delay'], outputs)
        if isinstance(delay, list):
            if not delay or any(isinstance(d, bool) or not isinstance(d, (int, float)) for d in delay):
                raise ValueError(f"Sequence step {label}: delay must be a number of seconds, got {delay!r}")
            delay = sum(delay)
        if isinstance(delay, bool) or not isinstance(delay, (int, float)) or delay < 0:
            raise ValueError(f"Sequence step {label}: delay must be a number of seconds, got {delay!r}")
        if delay:
            print(f"  Step {label}: waiting {delay:.1f} s")
            return not self._interrupt.wait(delay)
        return True

    def _run_parallel(self, branches, outputs, label):
        """Run the branches at the same time. All of them finish; the first error is then raised."""
        errors = []

        def run(branch, branch_label):
            try:
                self._run_step(branch, outputs, branch_label)
            except Exception as error:      # the other branches must not be left running unseen
                print(f"  Step {branch_label} failed: {type(error).__name__}: {error}")
                errors.append(error)

        threads = [threading.Thread(target=run, args=(branch, f"{label}.{i + 1}"), daemon=True)
                   for i, branch in enumerate(branches)]
        print(f"  Step {label}: {len(threads)} steps in parallel")
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        if errors:
            raise errors[0]

    def _get_sequence(self, sequence_name):
        if sequence_name not in self._sequences:
            raise ValueError(
                f"Unknown sequence '{sequence_name}'. "
                f"Available: {list(self._sequences.keys())}"
            )
        return self._sequences[sequence_name]

    def _get_component(self, label, component_name):
        if component_name == 'audio' and 'audio' not in self.components:
            raise ValueError(f"Sequence step {label}: sounds are no longer a component. Write the step as "
                             "'sound: <bank>' (or 'sound: <bank>/<file>', or a list of banks); "
                             "'goblin-speaks migrate' converts a config.")
        if component_name not in self.components:
            raise ValueError(
                f"Sequence step {label} references unknown component '{component_name}'. "
                f"Available: {list(self.components.keys())}"
            )
        return self.components[component_name]

    def _validate_action(self, label, component, component_name, action_name):
        if not isinstance(action_name, str) or not action_name:
            raise ValueError(f"Sequence step {label}: component '{component_name}' needs an 'action'")
        if action_name.startswith('_') or not callable(getattr(component, action_name, None)):
            raise ValueError(
                f"Sequence step {label}: component '{component_name}' "
                f"has no action '{action_name}'"
            )

    def _resolve_args(self, raw_args, outputs):
        resolved = {}
        for key, value in raw_args.items():
            resolved[key] = self._resolve_value(value, outputs)
        return resolved

    def _resolve_value(self, value, outputs):
        if isinstance(value, str) and value.startswith('$'):
            ref_name, *path = value[1:].split('.')
            if ref_name not in outputs:
                raise ValueError(
                    f"Sequence references output '${ref_name}' "
                    f"but it has not been produced yet. "
                    f"Available: {list(outputs.keys())}"
                )
            result = outputs[ref_name]
            for part in path:       # $audio_data.starts.post_fortune
                result = self._look_up(result, part, value)
            return result
        if isinstance(value, list):
            return [self._resolve_value(v, outputs) for v in value]
        if isinstance(value, dict):
            return {key: self._resolve_value(v, outputs) for key, v in value.items()}
        return value

    @staticmethod
    def _look_up(result, part, reference):
        if isinstance(result, dict) and part in result:
            return result[part]
        if isinstance(result, (list, tuple)) and part.isdigit() and int(part) < len(result):
            return result[int(part)]
        if not part.startswith('_') and hasattr(result, part):
            return getattr(result, part)
        options = list(result) if isinstance(result, dict) else \
            [name for name in dir(result) if not name.startswith('_')]
        raise ValueError(f"'{reference}': there is no '{part}' in the output. Available: {options}")

    def shutdown(self):
        if getattr(self, '_shut_down', False):      # safe to call twice
            return
        self._shut_down = True
        self._halt.set()                    # a running sequence stops after the step it is in
        self._interrupt.set()
        end = time.monotonic() + STOP_WAIT_S
        while self._running is not None and time.monotonic() < end:
            time.sleep(0.05)
        for activator in self.activators:
            if hasattr(activator, 'shutdown'):
                activator.shutdown()
        for name, component in self.components.items():
            if hasattr(component, 'shutdown'):
                print(f"Shutting down '{name}'...")
                component.shutdown()
        if self.audio is not None and hasattr(self.audio, 'shutdown'):
            print("Shutting down the audio player...")
            self.audio.shutdown()
