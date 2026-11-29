"""Replay native boss grabs with either player and a nearby partner."""
from native_probe import Probe

BOSS = 0x550
DOWN = 1 << 5
RIGHT = 1 << 7
ATTACK = 1 << 1


def load_stage(probe, boot, scene, section, stage):
    def press(button):
        probe.run(p1=button)
        probe.run()

    probe.restore(boot)
    press(265)  # Open the debug menu.
    for _ in range(8):
        press(DOWN)
    for _ in range(scene - 1):
        press(RIGHT)
    press(DOWN)
    for _ in range(section - 1):
        press(RIGHT)
    press(DOWN)
    press(256)

    for frame in range(2000):
        probe.run()
        if (frame > 300 and probe.word(0x32) == 6 and probe.word(0x76) == stage
                and probe.word(0x78) == 4 and not probe.word(0x6a)
                and probe.status()[0] and probe.word(0x3b0) and probe.word(0x350) < 3):
            return
    raise AssertionError(f"Scene {scene} did not load")


def encounter(probe, boot, scene, section, stage, advance, enemy_type, approach_phase):
    load_stage(probe, boot, scene, section, stage)
    probe.run(advance, p1=RIGHT, p2=RIGHT)
    for _ in range(1500):
        probe.run()
        x, depth = probe.word(BOSS + 8), probe.word(BOSS + 0x18)
        if (probe.word(BOSS + 0x10) == enemy_type and probe.word(BOSS + 0x3c) == approach_phase
                and not probe.word(BOSS + 0x14) and 38 <= x <= 214 and 28 <= depth <= 106):
            return probe.save(), x, depth
    raise AssertionError(f"Boss never reached a grabbable position in Scene {scene}")


def position(probe, player, x, depth):
    for address, value in (
        (0x328, x), (0x358, x), (0x338, depth), (0x32c, depth), (0x334, 0),
        (0x350, 0), (0x3f8, 0), (0x33b, 0), (0x33f, 0), (0x343, 0), (0x402, 0),
    ):
        probe.set_word(player, address, value)


def check_grab(probe, case, player, ready, hold_phase):
    def step(button):
        probe.run(p1=button if player == 1 else 0, p2=button if player == 2 else 0)

    state, x, depth = ready
    probe.restore(state)
    position(probe, player, x - 13, depth)
    position(probe, 3 - player, x + 3, depth)  # Idle partner starts closer to the boss.
    health = probe.word(BOSS + 0x26)
    for _ in range(10):
        step(RIGHT)
        if probe.player(player, 0x350) == 13:
            break
    else:
        raise AssertionError((case, player, "Walking grab did not start"))

    hold = probe.save()
    # Earlier builds use the same save layout with an empty boss grab owner.
    old_hold = hold[:-20] + bytes(16)
    for start in (hold, old_hold):
        probe.restore(start)
        probe.run(9)
        assert probe.word(BOSS + 0x3c) == hold_phase, (case, player, "Hold ended early")
        step(DOWN)
        step(DOWN | ATTACK)
        probe.run(5)
        assert probe.word(BOSS + 0x26) == health - 8, (case, player, "Head toss missed")
        assert not probe.status()[2], (case, player, "Core reported an error")

    probe.restore(hold)
    probe.run(140)
    assert probe.word(BOSS + 0x3c) != hold_phase, (case, player, "Hold never expired")
    assert probe.word(BOSS + 0x26) == health, (case, player, "Idle hold dealt damage")


def main():
    probe = Probe()
    try:
        probe.boot()
        boot = probe.save()
        cases = (
            ("Catwoman, Scene 3", 3, 3, 7, 450, 0xde, 7, 0x4e),
            ("Catwoman, Scene 4", 4, 3, 10, 450, 0xde, 7, 0x4e),
            ("Organ Grinder", 6, 2, 14, 225, 0xf4, 8, 0x25),
            ("Penguin", 7, 3, 17, 225, 0x98, 0x1b, 7),
        )
        for case, scene, section, stage, advance, enemy, approach, held in cases:
            ready = encounter(probe, boot, scene, section, stage, advance, enemy, approach)
            for player in (1, 2):
                check_grab(probe, case, player, ready, held)
            if case == "Catwoman, Scene 4":
                # Exercise the separate type-BA routine in a controlled boss fixture.
                state, _, _ = ready
                probe.restore(state)
                probe.set_word(1, BOSS + 0x10, 0xba)
                probe.run()
                variant = probe.save(), probe.word(BOSS + 8), probe.word(BOSS + 0x18)
                for player in (1, 2):
                    check_grab(probe, "Type-BA boss routine", player, variant, 0x1f)
            if case == "Penguin":
                state, x, depth = ready
                probe.restore(state)
                probe.set_word(1, BOSS + 0x3c, 0x49)
                probe.set_word(1, BOSS + 0x3e, 15)
                variant = probe.save(), x, depth
                for player in (1, 2):
                    check_grab(probe, "Penguin, alternate hold", player, variant, 11)
        print("Passed: all boss hold routines, both players, old saves and native hold expiry")
    finally:
        probe.close()


if __name__ == '__main__':
    main()
