"""Replay the Scene 7 dynamite pickup, carry and enemy handoff."""
from native_probe import Probe
from verify_boss_grabs import ATTACK, DOWN, RIGHT, load_stage, position

ENEMY = 0x550
DYNAMITE_TYPE = 0x136
HELD_DYNAMITE = 0x19b4
ACTOR_SLOTS = range(0x550, 0xeb0, 0xf0)


def ready_dynamite(probe, boot):
    load_stage(probe, boot, scene=7, section=1, stage=15)
    for _ in range(450):
        for slot in ACTOR_SLOTS:
            if (probe.word(slot + 0x10) == DYNAMITE_TYPE and probe.word(slot + 0x3c) == 2
                    and probe.word(slot + 0x40) >= 2 and probe.word(slot + 0x14) < 50
                    and 45 <= probe.word(slot + 8) <= 200):
                return probe.save(), slot
        probe.run(p1=RIGHT, p2=RIGHT)
    raise AssertionError("Scene 7 dynamite never became available")


def player_x(probe, player):
    return probe.player(player, 0x328) | probe.player(player, 0x329) << 8


def place_clown(probe, template, x, depth):
    probe.ram[ENEMY:ENEMY + 0xf0] = template
    for offset, value in (
        (8, x), (0x14, 0), (0x18, depth), (0x26, 40), (0x3c, 50),
        (0x3e, 0), (0x40, 90), (0x44, 0), (0x4e, 1),
    ):
        probe.set_word(1, ENEMY + offset, value)


def verify_pickup(probe, ready, holder, clown):
    def run(frames=1, player=holder, button=0):
        probe.run(frames, p1=button if player == 1 else 0, p2=button if player == 2 else 0)

    state, slot = ready
    partner = 3 - holder
    probe.restore(state)
    x, depth = probe.word(slot + 8), probe.word(slot + 0x18)
    position(probe, holder, x - 4, depth)
    position(probe, partner, x - 12, depth)  # The prop rolls nearer the idle partner.
    run(13)
    pickup_ready = probe.save()

    def pick_up():
        run(button=ATTACK)
        run(10)
        assert probe.word(slot + 0x3c) == 3, (holder, "Dynamite did not enter the carry phase")
        assert probe.word(HELD_DYNAMITE) == 1, (holder, "Dynamite was not reserved")
        assert probe.word(slot + 8) == player_x(probe, holder) + 18
        return probe.save()

    carry = pick_up()
    probe.restore(pickup_ready)
    assert pick_up() == carry, (holder, "Pending pickup failed to replay after loading")

    # Put the partner directly on the held object before walking past them.
    position(probe, partner, probe.word(slot + 8), depth)
    run(18, button=RIGHT)
    assert probe.word(slot + 0x3c) == 3
    assert probe.word(slot + 8) == player_x(probe, holder) + 18
    assert player_x(probe, holder) > player_x(probe, partner)
    run(button=ATTACK)
    run(6)
    assert probe.word(slot + 0x3c) != 3 and probe.word(HELD_DYNAMITE) == 0
    assert probe.word(slot + 8) > player_x(probe, holder) + 18

    probe.restore(carry)
    position(probe, partner, probe.word(slot + 8), depth)
    place_clown(probe, clown, player_x(probe, holder) + 10, depth)
    run(6, button=RIGHT)
    assert (probe.word(slot + 0x3c), probe.word(slot + 0x48)) == (4, ENEMY)
    assert probe.word(HELD_DYNAMITE) == 0

    probe.restore(carry)
    position(probe, partner, 160, depth)
    for other_slot in ACTOR_SLOTS:
        if other_slot not in (ENEMY, slot):
            probe.ram[other_slot:other_slot + 0xf0] = bytes(0xf0)
    place_clown(probe, clown, 170, depth)
    for _ in range(6):
        run(player=partner, button=RIGHT)
        if probe.player(partner, 0x350) == 13:
            break
    else:
        raise AssertionError((holder, "Partner could not grab while dynamite was carried"))
    run(player=partner, button=DOWN)
    run(player=partner, button=DOWN | ATTACK)
    run(6)
    assert probe.word(ENEMY + 0x26) == 32
    assert (probe.word(slot + 0x3c), probe.word(HELD_DYNAMITE)) == (3, 1)
    assert not probe.status()[2]

    if holder == 1:
        probe.restore(carry[:-20] + bytes(16))
        position(probe, partner, probe.word(slot + 8), depth)
        run(18, button=RIGHT)
        assert probe.word(slot + 8) == player_x(probe, holder) + 18


def verify_contested_pickup(probe, ready):
    state, slot = ready
    probe.restore(state)
    x, depth = probe.word(slot + 8), probe.word(slot + 0x18)
    position(probe, 1, x - 4, depth)
    position(probe, 2, x - 4, depth)
    probe.run(13)
    probe.run(p1=ATTACK, p2=ATTACK)
    probe.run(24)
    probe.run(12, p1=RIGHT)
    assert probe.word(slot + 0x3c) == 3 and probe.word(HELD_DYNAMITE) == 1
    assert probe.word(slot + 8) == player_x(probe, 1) + 18
    assert probe.word(slot + 8) != player_x(probe, 2) + 18


def main():
    probe = Probe()
    try:
        probe.boot()
        boot = probe.save()
        probe.run(450, p1=RIGHT, p2=RIGHT)
        clown = bytes(probe.ram[0x640:0x730])
        ready = ready_dynamite(probe, boot)
        for player in (1, 2):
            verify_pickup(probe, ready, player, clown)
        verify_contested_pickup(probe, ready)
        print("Passed: both dynamite carriers, contested pickup, saves, throw, enemy handoff and partner grab")
    finally:
        probe.close()


if __name__ == '__main__':
    main()
