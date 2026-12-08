package dev.minecraftlivechaos.action.minecraft;

import dev.minecraftlivechaos.action.ActionEnvironment;
import dev.minecraftlivechaos.action.ActionRequest;
import dev.minecraftlivechaos.action.ActionResult;
import dev.minecraftlivechaos.config.ModConfig;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.FluidTags;
import net.minecraft.network.protocol.game.ClientboundSetEntityMotionPacket;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.item.PrimedTnt;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

public final class MinecraftActionEnvironment implements ActionEnvironment {
    private static final Logger LOGGER = LoggerFactory.getLogger(MinecraftActionEnvironment.class);
    private final MinecraftServer server;
    private final Map<UUID, PendingRespawn> pendingRespawns = new HashMap<>();
    private final Map<UUID, Long> temporaryMobs = new HashMap<>();

    public MinecraftActionEnvironment(MinecraftServer server) {
        this.server = server;
    }

    @Override
    public boolean isServerThread() {
        return server.isSameThread();
    }

    @Override
    public boolean hasWorld() {
        return server.getAllLevels().iterator().hasNext();
    }

    @Override
    public boolean hasPlayer(String playerName) {
        return targetPlayer(playerName).isPresent();
    }

    @Override
    public boolean isRegisteredMob(String identifier) {
        return BuiltInRegistries.ENTITY_TYPE.getOptional(Identifier.tryParse(identifier))
                .map(type -> type.create(server.overworld(), EntitySpawnReason.TRIGGERED) instanceof Mob)
                .orElse(false);
    }

    @Override
    public boolean isRegisteredEffect(String identifier) {
        return BuiltInRegistries.MOB_EFFECT.getOptional(Identifier.tryParse(identifier)).isPresent();
    }

    @Override
    public ActionResult spawnMob(ActionRequest request) {
        var targetResult = requireTarget(request.targetPlayer());
        if (targetResult.failure != null) return targetResult.failure;
        ServerPlayer target = targetResult.player;
        ServerLevel level = target.level();
        var entityType = BuiltInRegistries.ENTITY_TYPE.getOptional(Identifier.tryParse(request.entityId()));
        if (entityType.isEmpty()) {
            return ActionResult.failure("invalid_entity", "Entity type is not a registered mob.");
        }
        int spawned = 0;
        for (int index = 0; index < request.count(); index++) {
            if (!(entityType.get().create(level, EntitySpawnReason.TRIGGERED) instanceof Mob mob)) {
                return ActionResult.failure(spawned == 0 ? "invalid_entity" : "partial_spawn",
                        spawned == 0 ? "Entity type is not a registered mob."
                                : "Spawned " + spawned + " of " + request.count() + " requested mobs.");
            }
            double angle = 2.0 * Math.PI * index / request.count();
            Vec3 position = nearbyPosition(level, mob, target.getX() + Math.cos(angle) * 3.0,
                    target.getZ() + Math.sin(angle) * 3.0, 1);
            if (position == null) {
                return ActionResult.failure(spawned == 0 ? "unsafe_spawn" : "partial_spawn",
                        spawned == 0 ? "No safe mob spawn position was found."
                                : "Spawned " + spawned + " of " + request.count() + " requested mobs.");
            }
            mob.setPos(position);
            mob.setYRot(target.getYRot());
            mob.setXRot(0.0F);
            if (!level.addFreshEntity(mob)) {
                return ActionResult.failure(spawned == 0 ? "spawn_failed" : "partial_spawn",
                        spawned == 0 ? "Minecraft rejected the mob spawn."
                                : "Spawned " + spawned + " of " + request.count() + " requested mobs.");
            }
            spawned++;
        }
        return ActionResult.success("Spawned " + request.count() + " mob(s) near " + target.getGameProfile().name() + ".");
    }

    @Override
    public ActionResult spawnTemporaryMob(ActionRequest request, ModConfig config) {
        var targetResult = requireTarget(request.targetPlayer());
        if (targetResult.failure != null) return targetResult.failure;
        ServerPlayer target = targetResult.player;
        var entityType = BuiltInRegistries.ENTITY_TYPE.getOptional(Identifier.tryParse(request.entityId()));
        if (entityType.isEmpty() || !(entityType.get().create(target.level(), EntitySpawnReason.TRIGGERED) instanceof Mob mob)) {
            return ActionResult.failure("invalid_entity", "Entity type is not a registered mob.");
        }
        ServerLevel level = target.level();
        Vec3 position = positionNearTarget(level, mob, target, config.mobSpawnDistance());
        if (position == null) return ActionResult.failure("unsafe_spawn", "No safe mob spawn position was found.");
        mob.setPos(position);
        mob.setYRot(target.getYRot());
        mob.setXRot(0.0F);
        if (!level.addFreshEntity(mob)) {
            return ActionResult.failure("spawn_failed", "Minecraft rejected the mob spawn.");
        }
        temporaryMobs.put(mob.getUUID(), (long) server.getTickCount() + config.temporaryMobLifetimeTicks());
        return ActionResult.success("Temporary mob spawned; it will be removed after "
                + config.temporaryMobLifetimeTicks() + " game ticks.");
    }

    @Override
    public ActionResult spawnPrimedTnt(ActionRequest request, ModConfig config) {
        var targetResult = requireTarget(request.targetPlayer());
        if (targetResult.failure != null) return targetResult.failure;
        ServerPlayer target = targetResult.player;
        ServerLevel level = target.level();
        Vec3 position = positionNearTarget(level, target, target, config.mobSpawnDistance());
        if (position == null) return ActionResult.failure("unsafe_spawn", "No safe TNT spawn position was found.");
        PrimedTnt tnt = new PrimedTnt(level, position.x, position.y, position.z, target);
        tnt.setFuse(config.tntFuseTicks());
        if (!level.addFreshEntity(tnt)) {
            return ActionResult.failure("spawn_failed", "Minecraft rejected the primed TNT spawn.");
        }
        return ActionResult.success("Primed TNT spawned with a " + config.tntFuseTicks() + "-tick fuse.");
    }

    @Override
    public ActionResult launchPlayer(ActionRequest request, ModConfig config) {
        var targetResult = requireTarget(request.targetPlayer());
        if (targetResult.failure != null) return targetResult.failure;
        ServerPlayer target = targetResult.player;
        Vec3 velocity = target.getDeltaMovement();
        target.setDeltaMovement(velocity.x, config.jumpVerticalVelocity(), velocity.z);
        target.connection.send(new ClientboundSetEntityMotionPacket(target));
        return ActionResult.success("Launched " + target.getGameProfile().name() + " upward.");
    }

    @Override
    public ActionResult killPlayer(ActionRequest request, ModConfig config) {
        var targetResult = requireTarget(request.targetPlayer());
        if (targetResult.failure != null) return targetResult.failure;
        ServerPlayer target = targetResult.player;
        if (target.isDeadOrDying()) {
            return ActionResult.failure("player_already_dead", "Target player is already in the death lifecycle.");
        }
        pendingRespawns.put(target.getUUID(),
                new PendingRespawn(target.position(), target.level().dimension(),
                        config.respawnSearchRadius()));
        target.kill(target.level());
        return ActionResult.success("Killed " + target.getGameProfile().name()
                + "; vanilla death and respawn will proceed.");
    }

    @Override
    public ActionResult killPlayer(ActionRequest request) {
        return killPlayer(request, ModConfig.defaults());
    }

    @Override
    public ActionResult createExplosion(ActionRequest request) {
        var targetResult = requireTarget(request.targetPlayer());
        if (targetResult.failure != null) return targetResult.failure;
        ServerPlayer target = targetResult.player;
        target.level().explode(target, target.getX(), target.getY(), target.getZ(),
                (float) request.radius(), Level.ExplosionInteraction.NONE);
        return ActionResult.success("Explosion created near " + target.getGameProfile().name() + ".");
    }

    @Override
    public ActionResult applyPotionEffect(ActionRequest request) {
        var targetResult = requireTarget(request.targetPlayer());
        if (targetResult.failure != null) return targetResult.failure;
        ServerPlayer target = targetResult.player;
        var effect = BuiltInRegistries.MOB_EFFECT.getOptional(Identifier.tryParse(request.effectId()));
        if (effect.isEmpty()) return ActionResult.failure("invalid_effect", "Effect ID is not registered.");
        target.addEffect(new MobEffectInstance(BuiltInRegistries.MOB_EFFECT.wrapAsHolder(effect.get()), request.durationTicks(),
                request.amplifier()));
        return ActionResult.success("Potion effect applied to " + target.getGameProfile().name() + ".");
    }

    @Override
    public ActionResult summonLightning(ActionRequest request) {
        var targetResult = requireTarget(request.targetPlayer());
        if (targetResult.failure != null) return targetResult.failure;
        ServerPlayer target = targetResult.player;
        ServerLevel level = target.level();
        var lightningType = BuiltInRegistries.ENTITY_TYPE.getValue(Identifier.fromNamespaceAndPath("minecraft", "lightning_bolt"));
        var lightning = lightningType.create(level, EntitySpawnReason.TRIGGERED);
        if (lightning == null) return ActionResult.failure("spawn_failed", "Minecraft could not create lightning.");
        lightning.setPos(target.getX(), target.getY(), target.getZ());
        if (!level.addFreshEntity(lightning)) {
            return ActionResult.failure("spawn_failed", "Minecraft rejected the lightning spawn.");
        }
        return ActionResult.success("Lightning summoned near " + target.getGameProfile().name() + ".");
    }

    public void endServerTick() {
        long tick = server.getTickCount();
        Iterator<Map.Entry<UUID, Long>> iterator = temporaryMobs.entrySet().iterator();
        while (iterator.hasNext()) {
            Map.Entry<UUID, Long> entry = iterator.next();
            if (tick < entry.getValue()) continue;
            Entity entity = findEntity(entry.getKey());
            if (entity != null && !entity.isRemoved()) entity.discard();
            iterator.remove();
        }
    }

    public void afterRespawn(ServerPlayer player) {
        PendingRespawn pending = pendingRespawns.remove(player.getUUID());
        if (pending == null) return;
        server.execute(() -> {
            if (player.isRemoved() || player.isDeadOrDying()) return;
            ServerLevel deathLevel = server.getLevel(pending.dimension);
            if (deathLevel == null) {
                LOGGER.warn("Could not restore respawn location for {}: death dimension is unavailable.",
                        player.getGameProfile().name());
                return;
            }
            Vec3 position = findSafePosition(deathLevel, player, pending.position.x,
                    pending.position.z, pending.searchRadius);
            if (position == null) {
                LOGGER.info("No safe nearby respawn location for {}; keeping vanilla spawn.",
                        player.getGameProfile().name());
                return;
            }
            if (!player.teleportTo(deathLevel, position.x, position.y, position.z, Set.of(),
                    player.getYRot(), player.getXRot(), false)) {
                LOGGER.warn("Could not teleport {} to a safe nearby respawn location.",
                        player.getGameProfile().name());
            }
        });
    }

    public void playerLeft(ServerPlayer player) {
        pendingRespawns.remove(player.getUUID());
    }

    public void stop() {
        for (UUID id : temporaryMobs.keySet()) {
            Entity entity = findEntity(id);
            if (entity != null && !entity.isRemoved()) entity.discard();
        }
        temporaryMobs.clear();
        pendingRespawns.clear();
    }

    private Entity findEntity(UUID id) {
        for (ServerLevel level : server.getAllLevels()) {
            Entity entity = level.getEntity(id);
            if (entity != null) return entity;
        }
        return null;
    }

    private Optional<ServerPlayer> targetPlayer(String requestedName) {
        String targetName = requestedName;
        if (server.isSingleplayer()) {
            var owner = server.getSingleplayerProfile();
            if (owner == null) return Optional.empty();
            targetName = owner.name();
        }
        return targetName == null || targetName.isBlank()
                ? Optional.empty()
                : Optional.ofNullable(server.getPlayerList().getPlayerByName(targetName));
    }

    private TargetResult requireTarget(String requestedName) {
        return targetPlayer(requestedName)
                .map(TargetResult::success)
                .orElseGet(() -> TargetResult.failure(ActionResult.failure("target_unavailable",
                        "Configured target player is not online.")));
    }

    private Vec3 nearbyPosition(ServerLevel level, Entity entity, double centerX, double centerZ, int radius) {
        return findSafePosition(level, entity, centerX, centerZ, radius);
    }

    private Vec3 positionNearTarget(ServerLevel level, Entity entity, ServerPlayer target, double distance) {
        Vec3 look = target.getLookAngle();
        double horizontalLength = Math.sqrt(look.x * look.x + look.z * look.z);
        double directionX = horizontalLength < 0.001 ? 1.0 : look.x / horizontalLength;
        double directionZ = horizontalLength < 0.001 ? 0.0 : look.z / horizontalLength;
        return nearbyPosition(level, entity,
                target.getX() + directionX * distance,
                target.getZ() + directionZ * distance,
                1);
    }

    private Vec3 findSafePosition(ServerLevel level, Entity entity, double centerX, double centerZ, int radius) {
        List<BlockPos> candidates = new ArrayList<>();
        int baseX = BlockPos.containing(centerX, 0, centerZ).getX();
        int baseZ = BlockPos.containing(centerX, 0, centerZ).getZ();
        for (int x = baseX - radius - 1; x <= baseX + radius + 1; x++) {
            for (int z = baseZ - radius - 1; z <= baseZ + radius + 1; z++) {
                double candidateX = x + 0.5;
                double candidateZ = z + 0.5;
                double dx = candidateX - centerX;
                double dz = candidateZ - centerZ;
                if (dx * dx + dz * dz <= radius * radius) candidates.add(new BlockPos(x, 0, z));
            }
        }
        candidates.sort(Comparator.comparingDouble(pos ->
                Math.pow(pos.getX() + 0.5 - centerX, 2) + Math.pow(pos.getZ() + 0.5 - centerZ, 2)));
        for (BlockPos candidate : candidates) {
            int y = level.getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES,
                    candidate.getX(), candidate.getZ());
            if (y <= level.getMinY() || y >= level.getMaxY() - 1) continue;
            BlockPos floorPos = new BlockPos(candidate.getX(), y - 1, candidate.getZ());
            BlockPos feetPos = new BlockPos(candidate.getX(), y, candidate.getZ());
            BlockPos headPos = feetPos.above();
            BlockState floor = level.getBlockState(floorPos);
            BlockState feet = level.getBlockState(feetPos);
            BlockState head = level.getBlockState(headPos);
            if (!floor.isFaceSturdy(level, floorPos, Direction.UP)
                    || hazardous(floor) || hazardous(feet) || hazardous(head)) continue;
            if (!feet.getFluidState().isEmpty() || !head.getFluidState().isEmpty()) continue;
            Vec3 position = new Vec3(candidate.getX() + 0.5, y, candidate.getZ() + 0.5);
            AABB box = entity.getBoundingBox().move(position.x - entity.getX(),
                    position.y - entity.getY(), position.z - entity.getZ());
            if (containsHazard(level, box) || !level.noCollision(entity, box)) continue;
            return position;
        }
        return null;
    }

    private static boolean containsHazard(ServerLevel level, AABB box) {
        int minX = BlockPos.containing(box.minX, 0, 0).getX();
        int minY = BlockPos.containing(0, box.minY, 0).getY();
        int minZ = BlockPos.containing(0, 0, box.minZ).getZ();
        int maxX = BlockPos.containing(Math.nextDown(box.maxX), 0, 0).getX();
        int maxY = BlockPos.containing(0, Math.nextDown(box.maxY), 0).getY();
        int maxZ = BlockPos.containing(0, 0, Math.nextDown(box.maxZ)).getZ();
        for (int x = minX; x <= maxX; x++) {
            for (int y = minY; y <= maxY; y++) {
                for (int z = minZ; z <= maxZ; z++) {
                    BlockState state = level.getBlockState(new BlockPos(x, y, z));
                    if (hazardous(state) || !state.getFluidState().isEmpty()) return true;
                }
            }
        }
        return false;
    }

    private static boolean hazardous(BlockState state) {
        return state.is(BlockTags.FIRE)
                || state.getFluidState().is(FluidTags.LAVA)
                || state.is(Blocks.CACTUS)
                || state.is(Blocks.MAGMA_BLOCK)
                || state.is(Blocks.CAMPFIRE)
                || state.is(Blocks.SOUL_CAMPFIRE)
                || state.is(Blocks.SWEET_BERRY_BUSH)
                || state.is(Blocks.WITHER_ROSE)
                || state.is(Blocks.POWDER_SNOW);
    }

    private record PendingRespawn(Vec3 position, ResourceKey<Level> dimension, int searchRadius) {}

    private record TargetResult(ServerPlayer player, ActionResult failure) {
        private static TargetResult success(ServerPlayer player) {
            return new TargetResult(player, null);
        }

        private static TargetResult failure(ActionResult failure) {
            return new TargetResult(null, failure);
        }
    }
}
