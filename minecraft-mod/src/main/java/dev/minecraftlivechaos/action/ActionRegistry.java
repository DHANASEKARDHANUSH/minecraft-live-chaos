package dev.minecraftlivechaos.action;

import dev.minecraftlivechaos.action.impl.ExplosionAction;
import dev.minecraftlivechaos.action.impl.KillPlayerAction;
import dev.minecraftlivechaos.action.impl.LightningAction;
import dev.minecraftlivechaos.action.impl.PotionEffectAction;
import dev.minecraftlivechaos.action.impl.SpawnMobAction;
import dev.minecraftlivechaos.action.impl.SpawnTemporaryMobAction;
import dev.minecraftlivechaos.action.impl.PrimedTntAction;
import dev.minecraftlivechaos.action.impl.JumpPlayerAction;

import java.util.EnumMap;
import java.util.Map;
import java.util.Optional;

public final class ActionRegistry {
    private final Map<ActionType, GameAction> actions = new EnumMap<>(ActionType.class);

    public ActionRegistry() {
        register(new SpawnMobAction());
        register(new SpawnTemporaryMobAction());
        register(new PrimedTntAction());
        register(new JumpPlayerAction());
        register(new KillPlayerAction());
        register(new ExplosionAction());
        register(new PotionEffectAction());
        register(new LightningAction());
    }

    public void register(GameAction action) {
        actions.put(action.type(), action);
    }

    public Optional<GameAction> find(ActionType type) {
        return Optional.ofNullable(actions.get(type));
    }
}

