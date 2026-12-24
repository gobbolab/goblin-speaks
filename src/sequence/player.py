import inspect
import threading
import time
from config import Config
from sequence import timeline


STOP_WAIT_S = 2.0       # how long shutdown lets a running sequence reach the end of what it is doing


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
        self._perform(timeline.load(sequence))
        if self._interrupt.is_set():
            print(f"Sequence '{sequence_name}' stopped early: {'shutting down' if self._halt.is_set() else 'stopped'}.")
            return "stopped"
        print(f"Sequence '{sequence_name}' finished.")
        return "finished"

    def stop_current(self):
        """End the sequence that is playing, or the draft being tried: nothing further starts, and waits end at once."""
        self._interrupt.set()

    def run_draft(self, sequence, label="draft"):
        """Run a sequence that is not one of the configured ones, such as one being edited. It is checked first,
        like any sequence, and is not counted in the play log. Returns "finished" or "stopped"."""
        self._check(sequence)
        with self._running_lock:            # the motors and the speaker are shared, so a trigger waits for the next time
            if self._running is not None:
                raise ValueError(f"The sequence '{self._running}' is playing. Wait for it to end.")
            self._running = label
        try:
            self._interrupt.clear()
            if self._halt.is_set():
                return "stopped"
            print(f"Running the {label}...")
            self._perform(timeline.load(sequence))
            return "stopped" if self._interrupt.is_set() else "finished"
        finally:
            with self._running_lock:
                self._running = None

    # ----- checking -----

    def _check(self, sequence):
        """Raise ValueError for the first thing wrong with a sequence, before any of it runs."""
        for label, message in self.problems(sequence):
            where = f"Block {label}: " if label.isdigit() else "The sounds: " if label else ""
            raise ValueError(where + message)

    def problems(self, sequence):
        """[(where, message)] for everything wrong: where is a block's number from 1, "sounds", or "" for the
        sequence as a whole. One message for each place."""
        try:
            sequence = timeline.load(sequence)
        except ValueError as error:
            return [("", str(error))]
        found = []
        extra = [key for key in sequence if key not in timeline.SEQUENCE_KEYS]
        if extra:
            found.append(("", f"a sequence takes 'sounds' and 'blocks', not '{extra[0]}'"))
        track = []
        try:
            track = self._check_track(sequence.get('sounds'))
        except ValueError as error:
            found.append(("sounds", str(error)))
        blocks = sequence.get('blocks') or []
        if not isinstance(blocks, list):
            return found + [("", "'blocks' must be a list")]

        names = {}
        for number, block in enumerate(blocks, 1):
            name = block.get('name') if isinstance(block, dict) else None
            if name is None:
                continue
            if not isinstance(name, str) or not name or name == timeline.ALL or name in track:
                found.append((str(number), f"'{name}' cannot be a block's name: it must be text that is not "
                              "'sounds' or one of the sounds"))
            elif name in names:
                found.append((str(number), f"two blocks are named '{name}'"))
            else:
                names[name] = block
        for number, block in enumerate(blocks, 1):
            try:
                self._check_block(block, track, names)
            except ValueError as error:
                found.append((str(number), str(error)))
        for number, block in enumerate(blocks, 1):
            if isinstance(block, dict) and self._waits_for_itself(block, names):
                found.append((str(number), "it is 'after' a block that is, in the end, after this one"))
        return found

    def _check_track(self, value):
        """The banks of the sounds that play one after another."""
        refs = timeline.as_list(value)
        if not all(isinstance(r, str) and r.strip() and not r.startswith('$') for r in refs):
            raise ValueError("'sounds' is a list of sound banks like fortune, or single sounds like fortune/greeting")
        if refs and self.audio is None:
            raise ValueError("there is no audio player, so no sound can play")
        return [timeline.bank_of(r) for r in refs]

    def _check_block(self, block, track, names):
        if not isinstance(block, dict):
            raise ValueError(f"a block must be a map of fields, got {block!r}")
        is_sound = 'sound' in block
        allowed = timeline.SOUND_BLOCK_KEYS if is_sound else timeline.COMPONENT_BLOCK_KEYS
        extra = [key for key in block if key not in allowed]
        if extra:
            raise ValueError(f"a {'sound' if is_sound else 'component'} block takes {', '.join(allowed)}, "
                             f"not '{extra[0]}'")
        self._check_start(block, track, names)
        if is_sound:
            ref = block['sound']
            if not isinstance(ref, str) or not ref.strip() or ref.startswith('$'):
                raise ValueError("'sound' must be a sound bank like fortune, or one sound like fortune/greeting")
            if self.audio is None:
                raise ValueError("there is no audio player, so it cannot play a sound")
            return
        component_name = block.get('component')
        component = self._get_component(component_name)
        self._validate_action(component, component_name, block.get('action'))
        args = block.get('args', {})
        if not isinstance(args, dict):
            raise ValueError(f"'args' must be a map of names to values, got {args!r}")
        self._check_arguments(f"{component_name}.{block['action']}", getattr(component, block['action']), args,
                              'during' in block)
        if 'during' in block:
            self._check_during(block, track)

    def _check_start(self, block, track, names):
        wait = block.get('wait', 0)
        if isinstance(wait, bool) or not isinstance(wait, (int, float)) or wait < 0:
            raise ValueError(f"'wait' must be a number of seconds, got {wait!r}")
        if 'with' in block and 'after' in block:
            raise ValueError("use 'with' or 'after', not both")
        if 'with' in block and block['with'] not in track:
            raise ValueError(f"'with' names a sound in 'sounds', and '{block['with']}' is not one")
        if 'after' in block:
            targets = timeline.as_list(block['after'])
            if not targets:
                raise ValueError("'after' names nothing")
            for target in targets:
                if target == timeline.ALL and track:
                    continue
                if not isinstance(target, str) or (target not in track and target not in names):
                    raise ValueError(f"'after' names a sound, 'sounds' or a block's name, and '{target}' is none of them")

    @staticmethod
    def _during_banks(block, track):
        return track if block['during'] == timeline.ALL else timeline.as_list(block['during'])

    def _check_during(self, block, track):
        if any(key in block for key in timeline.START_KEYS):
            raise ValueError("a block with 'during' starts with its sounds, so it takes no 'with', 'after' or 'wait'")
        banks = self._during_banks(block, track)
        if not banks or not track or any(bank not in track for bank in banks):
            raise ValueError(f"'during' names sounds in 'sounds', got {block['during']!r}")
        first = track.index(banks[0])
        if [track.index(bank) for bank in banks] != list(range(first, first + len(banks))):
            raise ValueError("'during' must be sounds that play one after another, in order; use another block "
                             "for a later one")

    @staticmethod
    def _waits_for_itself(block, names):
        seen, todo = [], list(timeline.as_list(block.get('after')))
        while todo:
            target = todo.pop()
            other = names.get(target) if isinstance(target, str) else None
            if other is None or any(other is s for s in seen):
                continue
            if other is block:
                return True
            seen.append(other)
            todo += timeline.as_list(other.get('after'))
        return False

    @staticmethod
    def _check_arguments(name, method, args, follows):
        """The names in 'args' are ones the action takes, and the ones it cannot do without are given."""
        for value in args.values():
            if timeline.has_reference(value):
                raise ValueError(f"'{value}': there are no $results; use 'during', 'with' or 'after'")
        if 'during' in args:
            raise ValueError("'during' belongs to the block, beside 'action', not in its args")
        try:
            parameters = inspect.signature(method).parameters
        except (TypeError, ValueError):         # something that cannot be inspected: find out when it runs
            return
        named = {key: p for key, p in parameters.items()
                 if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)}
        takes_any = any(p.kind is p.VAR_KEYWORD for p in parameters.values())
        unknown = [key for key in args if key not in named]
        if unknown and not takes_any:
            raise ValueError(f"{name} has no argument '{unknown[0]}'. It takes: {', '.join(named) or 'no arguments'}")
        if follows and 'audio_data' not in named and not takes_any:
            raise ValueError(f"{name} cannot follow the sounds, so it takes no 'during'")
        if follows and ('audio_data' in args or 'duration' in args):
            raise ValueError(f"{name} lasts as long as its 'during' sounds, so it takes no audio_data or duration")
        given = set(args) | ({'audio_data'} if follows else set())
        missing = [key for key, p in named.items() if p.default is p.empty and key not in given]
        if missing:
            raise ValueError(f"{name} needs '{missing[0]}' in its args")
        if {'audio_data', 'duration'} <= set(named) and not given & {'audio_data', 'duration'}:
            raise ValueError(f"{name} needs to know how long: give the block 'during', or 'duration' in its args")

    # ----- running -----

    def _perform(self, sequence):
        """Start the sounds, and each block at its moment. All of it finishes; the first error is then raised."""
        refs = timeline.as_list(sequence.get('sounds'))
        blocks = sequence.get('blocks') or []
        track = [timeline.bank_of(r) for r in refs]
        played = None
        began = time.monotonic()
        if refs:
            print(f"  Sounds: {', '.join(refs)}")
            played = self.audio.play_sequence(list(refs), block=False)
        errors = []
        states = [{"done": threading.Event(), "ok": False, "at": began} for _ in blocks]
        by_name = {block['name']: states[i] for i, block in enumerate(blocks) if 'name' in block}

        def run(number, block, state):
            try:
                if self._wait_for_start(block, track, played, began, by_name):
                    self._run_block(number, block, track, played)
                    state["ok"] = not self._interrupt.is_set()
            except Exception as error:      # the other blocks must not be left running unseen
                print(f"  Block {number} failed: {type(error).__name__}: {error}")
                errors.append(error)
            finally:
                state["at"] = time.monotonic()
                state["done"].set()

        threads = [threading.Thread(target=run, args=(i + 1, block, states[i]), daemon=True)
                   for i, block in enumerate(blocks)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        if errors:
            raise errors[0]
        if played is not None:              # the sequence lasts until its sounds are over
            self._interrupt.wait(max(0.0, began + float(played) - time.monotonic()))

    def _wait_for_start(self, block, track, played, began, by_name):
        """Wait until it is the block's turn. False if it should not run: stopped, or what it follows failed."""
        def sound_time(table, bank):
            times = getattr(played, table, {})
            if bank not in times:
                raise ValueError(f"the sound '{bank}' did not play, so nothing can be timed by it")
            return began + times[bank]

        moment = began
        if 'during' in block:
            moment = began + self._window(played, self._during_banks(block, track))[0]
        elif 'with' in block:
            moment = sound_time('starts', block['with'])
        for target in timeline.as_list(block.get('after')):
            if target == timeline.ALL:
                moment = max(moment, began + float(played))
            elif target in track:
                moment = max(moment, sound_time('ends', target))
            else:
                state = by_name[target]
                while not state["done"].wait(0.05):
                    if self._interrupt.is_set():
                        return False
                if not state["ok"]:
                    return False
                moment = max(moment, state["at"])
        remaining = moment + block.get('wait', 0) - time.monotonic()
        if remaining > 0 and self._interrupt.wait(remaining):
            return False
        return not self._interrupt.is_set()

    def _run_block(self, number, block, track, played):
        if 'sound' in block:
            from audio.audio_player import split_ref
            print(f"  Block {number}: sound {block['sound']}")
            result = self.audio.play(*split_ref(block['sound']), block=False)
            self._interrupt.wait(float(result or 0))
            return
        component_name, action_name = block['component'], block['action']
        args = dict(block.get('args', {}))
        print(f"  Block {number}: {component_name}.{action_name}({args if args else ''})"
              + (f" during {', '.join(self._during_banks(block, track))}" if 'during' in block else ""))
        if 'during' in block:
            args['audio_data'] = self._stretch(played, self._during_banks(block, track))
        getattr(self._get_component(component_name), action_name)(**args)

    @staticmethod
    def _window(played, banks):
        """(start, end) seconds, within the sounds, of the stretch these banks play."""
        starts = [played.starts[b] for b in banks if b in played.starts]
        ends = [played.ends[b] for b in banks if b in played.ends]
        if not starts or not ends:
            raise ValueError(f"none of the sounds {', '.join(banks)} played")
        return min(starts), max(ends)

    @classmethod
    def _stretch(cls, played, banks):
        """The sound result for just that stretch of the sounds, timed from its own start."""
        from audio.audio_player import PlayedSequence
        from audio.envelope import MouthTrack, STEP
        start, end = cls._window(played, banks)
        mouth = played.mouth
        if mouth is not None:
            step = getattr(mouth, 'step', STEP)
            part = MouthTrack(mouth[round(start / step):round(end / step)])
            part.step = step
            mouth = part
        spans = [(bank, a - start, b - start) for bank, a, b in played.spans if a >= start - 1e-9 and b <= end + 1e-9]
        starts = {bank: at - start for bank, at in played.starts.items() if start - 1e-9 <= at < end}
        return PlayedSequence(end - start, starts, mouth, spans)

    def _get_sequence(self, sequence_name):
        if sequence_name not in self._sequences:
            raise ValueError(
                f"Unknown sequence '{sequence_name}'. "
                f"Available: {list(self._sequences.keys())}"
            )
        return self._sequences[sequence_name]

    def _get_component(self, component_name):
        if component_name == 'audio' and 'audio' not in self.components:
            raise ValueError("sounds are no longer a component. Put the bank in 'sounds', or write a block "
                             "'sound: <bank>'.")
        if component_name not in self.components:
            raise ValueError(
                f"there is no component '{component_name}' (unknown component). "
                f"Available: {list(self.components.keys())}"
            )
        return self.components[component_name]

    def _validate_action(self, component, component_name, action_name):
        if not isinstance(action_name, str) or not action_name:
            raise ValueError(f"component '{component_name}' needs an 'action'")
        if action_name.startswith('_') or not callable(getattr(component, action_name, None)):
            raise ValueError(f"component '{component_name}' has no action '{action_name}'")

    def shutdown(self):
        if getattr(self, '_shut_down', False):      # safe to call twice
            return
        self._shut_down = True
        self._halt.set()                    # a running sequence starts nothing more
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
