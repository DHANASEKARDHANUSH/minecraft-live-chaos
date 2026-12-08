package dev.minecraftlivechaos.action;

import dev.minecraftlivechaos.config.ModConfig;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class GameActionsTest {
    private final ActionRegistry registry = new ActionRegistry();
    private final FakeEnvironment environment = new FakeEnvironment();
    private final ModConfig enabledConfig = new ModConfig(false, 8765, 16_384, 120, 5,
            4.0, 12_000, 4, true, true, true, true, false, 20, 200, 3.0, 1.5, 10,
            ModConfig.SUPPORTED_TEMPORARY_MOBS, "");

    @Test
    void spawnMobCallsRegisteredMobOperation() {
        ActionResult result = run(ActionType.SPAWN_MOB,
                new ActionRequest(null, ActionType.SPAWN_MOB, "Alex", "minecraft:pig", 2, 0, null, 0, 0));
        assertTrue(result.success());
        assertEquals("spawn", environment.lastOperation);
    }

    @Test
    void killPlayerCallsKillOperation() {
        ActionResult result = run(ActionType.KILL_PLAYER,
                new ActionRequest(null, ActionType.KILL_PLAYER, "Alex", null, 0, 0, null, 0, 0));
        assertTrue(result.success());
        assertEquals("kill", environment.lastOperation);
    }

    @Test
    void temporaryMobUsesAllowlistedSpawnOperation() {
        ActionResult result = run(ActionType.SPAWN_TEMPORARY_MOB,
                new ActionRequest(null, ActionType.SPAWN_TEMPORARY_MOB, "Alex",
                        "minecraft:zombie", 1, 0, null, 0, 0));
        assertTrue(result.success());
        assertEquals("temporary_mob", environment.lastOperation);
        assertEquals(200, environment.lastConfig.temporaryMobLifetimeTicks());
    }

    @Test
    void destructiveTemporaryMobRequiresExplicitProtectionOverride() {
        ActionResult result = run(ActionType.SPAWN_TEMPORARY_MOB,
                new ActionRequest(null, ActionType.SPAWN_TEMPORARY_MOB, "Alex",
                        "minecraft:ender_dragon", 1, 0, null, 0, 0));
        assertEquals("mob_not_allowed", result.reasonCode());
        assertEquals(null, environment.lastOperation);
    }

    @Test
    void temporaryMobRejectsUnknownRegistryEntities() {
        environment.registeredMob = false;
        ActionResult result = run(ActionType.SPAWN_TEMPORARY_MOB,
                new ActionRequest(null, ActionType.SPAWN_TEMPORARY_MOB, "Alex",
                        "minecraft:zombie", 1, 0, null, 0, 0));
        assertEquals("invalid_entity", result.reasonCode());
        assertEquals(null, environment.lastOperation);
    }

    @Test
    void primedTntAndJumpUseConfiguredParameters() {
        ActionResult tnt = run(ActionType.PRIMED_TNT,
                new ActionRequest(null, ActionType.PRIMED_TNT, "Alex", null, 0, 0, null, 0, 0));
        assertTrue(tnt.success());
        assertEquals("primed_tnt", environment.lastOperation);
        assertEquals(20, environment.lastConfig.tntFuseTicks());

        ActionResult jump = run(ActionType.JUMP_PLAYER,
                new ActionRequest(null, ActionType.JUMP_PLAYER, "Alex", null, 0, 0, null, 0, 0));
        assertTrue(jump.success());
        assertEquals("jump", environment.lastOperation);
        assertEquals(1.5, environment.lastConfig.jumpVerticalVelocity());
    }

    @Test
    void explosionCallsExplosionOperation() {
        ActionResult result = run(ActionType.EXPLOSION,
                new ActionRequest(null, ActionType.EXPLOSION, "Alex", null, 0, 2, null, 0, 0));
        assertTrue(result.success());
        assertEquals("explosion", environment.lastOperation);
    }

    @Test
    void potionEffectCallsEffectOperation() {
        ActionResult result = run(ActionType.POTION_EFFECT,
                new ActionRequest(null, ActionType.POTION_EFFECT, "Alex", null, 0, 0,
                        "minecraft:speed", 200, 1));
        assertTrue(result.success());
        assertEquals("potion", environment.lastOperation);
    }

    @Test
    void lightningCallsLightningOperation() {
        ActionResult result = run(ActionType.LIGHTNING,
                new ActionRequest(null, ActionType.LIGHTNING, "Alex", null, 0, 0, null, 0, 0));
        assertTrue(result.success());
        assertEquals("lightning", environment.lastOperation);
    }

    @Test
    void rejectsUnregisteredEntityIdentifierBeforeSpawning() {
        environment.registeredMob = false;
        ActionResult result = run(ActionType.SPAWN_MOB,
                new ActionRequest(null, ActionType.SPAWN_MOB, "Alex", "minecraft:not_a_real_mob", 1, 0, null, 0, 0));
        assertEquals("invalid_entity", result.reasonCode());
        assertEquals(null, environment.lastOperation);
    }

    @Test
    void rejectsUnavailableWorldAndPlayer() {
        environment.worldAvailable = false;
        ActionResult noWorld = run(ActionType.LIGHTNING,
                new ActionRequest(null, ActionType.LIGHTNING, "Alex", null, 0, 0, null, 0, 0));
        assertEquals("world_unavailable", noWorld.reasonCode());

        environment.worldAvailable = true;
        environment.playerAvailable = false;
        ActionResult noPlayer = run(ActionType.SPAWN_MOB,
                new ActionRequest(null, ActionType.SPAWN_MOB, "Alex", "minecraft:pig", 1, 0, null, 0, 0));
        assertEquals("player_unavailable", noPlayer.reasonCode());
    }

    @Test
    void rejectsWrongThreadAndDangerousActionDefaults() {
        environment.serverThread = false;
        ActionResult wrongThread = run(ActionType.SPAWN_MOB,
                new ActionRequest(null, ActionType.SPAWN_MOB, "Alex", "minecraft:pig", 1, 0, null, 0, 0));
        assertEquals("wrong_thread", wrongThread.reasonCode());

        environment.serverThread = true;
        ActionResult disabled = registry.find(ActionType.KILL_PLAYER).orElseThrow().execute(environment,
                ModConfig.defaults(), new ActionRequest(null, ActionType.KILL_PLAYER, "Alex", null, 0, 0, null, 0, 0));
        assertEquals("action_disabled", disabled.reasonCode());
        assertFalse(ModConfig.defaults().allowKillPlayer());
    }

    @Test
    void enforcesConfiguredActionBounds() {
        ActionResult tooManyMobs = run(ActionType.SPAWN_MOB,
                new ActionRequest(null, ActionType.SPAWN_MOB, "Alex", "minecraft:pig", 6, 0, null, 0, 0));
        assertEquals("limit_exceeded", tooManyMobs.reasonCode());

        ActionResult largeExplosion = run(ActionType.EXPLOSION,
                new ActionRequest(null, ActionType.EXPLOSION, "Alex", null, 0, 4.5, null, 0, 0));
        assertEquals("limit_exceeded", largeExplosion.reasonCode());
    }

    private ActionResult run(ActionType type, ActionRequest request) {
        return registry.find(type).orElseThrow().execute(environment, enabledConfig, request);
    }

    private static final class FakeEnvironment implements ActionEnvironment {
        private boolean serverThread = true;
        private boolean worldAvailable = true;
        private boolean playerAvailable = true;
        private boolean registeredMob = true;
        private String lastOperation;
        private ModConfig lastConfig;

        @Override public boolean isServerThread() { return serverThread; }
        @Override public boolean hasWorld() { return worldAvailable; }
        @Override public boolean hasPlayer(String name) { return playerAvailable; }
        @Override public boolean isRegisteredMob(String id) { return registeredMob; }
        @Override public boolean isRegisteredEffect(String id) { return true; }
        @Override public ActionResult spawnMob(ActionRequest request) { lastOperation = "spawn"; return ActionResult.success("spawned"); }
        @Override public ActionResult spawnTemporaryMob(ActionRequest request, ModConfig config) { lastOperation = "temporary_mob"; lastConfig = config; return ActionResult.success("spawned"); }
        @Override public ActionResult spawnPrimedTnt(ActionRequest request, ModConfig config) { lastOperation = "primed_tnt"; lastConfig = config; return ActionResult.success("spawned"); }
        @Override public ActionResult launchPlayer(ActionRequest request, ModConfig config) { lastOperation = "jump"; lastConfig = config; return ActionResult.success("launched"); }
        @Override public ActionResult killPlayer(ActionRequest request) { lastOperation = "kill"; return ActionResult.success("killed"); }
        @Override public ActionResult createExplosion(ActionRequest request) { lastOperation = "explosion"; return ActionResult.success("exploded"); }
        @Override public ActionResult applyPotionEffect(ActionRequest request) { lastOperation = "potion"; return ActionResult.success("applied"); }
        @Override public ActionResult summonLightning(ActionRequest request) { lastOperation = "lightning"; return ActionResult.success("summoned"); }
    }
}

