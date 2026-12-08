# Shared contracts

`protocol-v1.schema.json` describes the action-request envelope currently accepted by the Fabric mod. `action-ack-v1.schema.json` describes its acknowledgements. The Python Pydantic wire models in `backend/src/mlc_backend/protocol.py` implement those contracts and validate unknown fields strictly.

Wire v1 uses `action.request` and `action.ack`. Existing actions remain unchanged; `SPAWN_TEMPORARY_MOB`, `PRIMED_TNT`, and `JUMP_PLAYER` are additive action types with strict parameter shapes. Transport authentication is separate from the JSON envelope: backend sends its generated pairing token as an Authorization bearer header and the loopback Fabric listener requires it. Normalized platform events remain internal to Python and are not sent as action protocol messages.

