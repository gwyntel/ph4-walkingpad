# KingSmith BLE Protocol Specification
## Extracted from blutter decompilation of KSFit app

---

## 1. Device Protocol Types (DeviceProtocolType enum)

| Value | Name | Description |
|-------|------|-------------|
| 0 | singleTM | Single treadmill |
| 1 | doubleTM | Double treadmill (walking pad) |
| 2 | ftmsTM | FTMS Treadmill (standard) |
| 3 | ftmsRower | FTMS Rower |
| 4 | spinning | Spinning bike |
| 5 | ftmsSpinning | FTMS Spinning bike |
| 6 | dumbbell | Dumbbell (KS-Dumbell) |
| 7 | skipping | Jump rope |
| 8 | remoteCtrl | Remote control |
| 9 | unknown | Unknown |

---

## 2. BLE Service and Characteristic UUIDs

### Primary (Legacy/Custom) Service - Single/Double TM
| UUID | Role |
|------|------|
| **Service**: `00001234-0000-1000-8000-00805f9b34fb` | Main custom service |
| **Write Char**: `00011234-0000-1000-8000-00805f9b34fb` | Write commands |
| **Notify Char**: `00021234-0000-1000-8000-00805f9b34fb` | Receive notifications |

### Secondary Custom Service
| UUID | Role |
|------|------|
| **Service**: `0000fee7-0000-1000-8000-00805f9b34fb` | Service discovery list entry |
| **Service**: `0000fe00-0000-1000-8000-00805f9b34fb` | Service discovery list entry |
| **Read Char**: `0000fe02-0000-1000-8000-00805f9b34fb` | Read characteristic |
| **Write Char**: `0000fe01-0000-1000-8000-00805f9b34fb` | Write characteristic |
| **Char**: `1d14d6ee-fd63-4fa1-bfa4-8f47b42119f0` | Additional characteristic (OTA?) |

Write characteristics candidates:
- `0000fed7-0000-1000-8000-00805f9b34fb`
- `0001fed7-0000-1000-8000-00805f9b34fb`
- `0002fed7-0000-1000-8000-00805f9b34fb`

Read/Notify characteristics candidates:
- `0000fed8-0000-1000-8000-00805f9b34fb`
- `0001fed8-0000-1000-8000-00805f9b34fb`
- `0002fed8-0000-1000-8000-00805f9b34fb`
- `0000fed9-0000-1000-8000-00805f9b34fb`

Additional char: `00000002-0000-1000-8000-00805f9b34fb`

### FTMS Treadmill Service
| UUID | Role |
|------|------|
| **Service**: `00001826-0000-1000-8000-00805f9b34fb` | FTMS Service UUID |
| **Service**: `0000fdf0-0000-1000-8000-00805f9b34fb` | Supplement service |
| **Read/Notify**: `00002acc-0000-1000-8000-00805f9b34fb` | Treadmill Data (standard FTMS) |
| **Read/Notify**: `00002ad6-0000-1000-8000-00805f9b34fb` | Rowing Data |
| **Read/Notify**: `00002ad3-0000-1000-8000-00805f9b34fb` | Training Status |
| **Write**: `00002ad1-0000-1000-8000-00805f9b34fb` | FTMS Control Point (write commands) |
| **Notify**: `00002ad2-0000-1000-8000-00805f9b34fb` | FTMS Control Point (response) |
| **Read/Notify**: `00002ad9-0000-1000-8000-00805f9b34fb` | Control Status (t2AD9) |
| **Read/Notify**: `00002ada-0000-1000-8000-00805f9b34fb` | Additional data |
| **Read**: `00002a28-0000-1000-8000-00805f9b34fb` | Firmware Version |
| **Read**: `00002a29-0000-1000-8000-00805f9b34fb` | Manufacturer Name |
| **Read/Notify**: `00002acd-0000-1000-8000-00805f9b34fb` | Treadmill Data (supplement) |
| **Read/Notify**: `00002ad4-0000-1000-8000-00805f9b34fb` | Fitness Machine Status |
| **Read/Notify**: `00002ad5-0000-1000-8000-00805f9b34fb` | Fitness Machine |
| **Read/Notify**: `00002ad7-0000-1000-8000-00805f9b34fb` | Fitness Machine |
| **Read/Notify**: `00002ad8-0000-1000-8000-00805f9b34fb` | Fitness Machine |

### Rower-specific characteristics
| UUID | Role |
|------|------|
| `f7fd000b-33c5-be85-ed48-3bf61c52e224` | Row Machine Feature |
| `02f00000-0000-0000-0000-00000000ff02` | Control (t2AD9 area) |

### Supplement/custom characteristics
| UUID | Role |
|------|------|
| `0000fff1-0000-1000-8000-00805f9b34fb` | Supplement write |
| `0000fff2-0000-1000-8000-00805f9b34fb` | Supplement read/notify |
| `24e2521c-f63b-48ed-85be-c5330b00fdf7` | Custom characteristic |
| `24e2521c-f63b-48ed-85be-c5330d00fdf7` | Custom characteristic |
| `32e2314c-0000-0000-0000-00000000fdf1` | Custom characteristic |
| `32e2314c-0000-0000-0000-00000000fdf2` | Custom characteristic |

### Complete FTMS Characteristic List (from pp+0x17df8)
```
00002a26, 00002a28, 00002a29,
00002acc, 00002acd,
00002ad1, 00002ad2, 00002ad3, 00002ad4, 00002ad5, 00002ad6, 00002ad7,
00002ad8, 00002ad9, 00002ada,
24e2521c-f63b-48ed-85be-c5330b00fdf7,
24e2521c-f63b-48ed-85be-c5330d00fdf7,
32e2314c-0000-0000-0000-00000000fdf1,
32e2314c-0000-0000-0000-00000000fdf2
```

---

## 3. Protocol Class - Custom Protocol (protocol.dart)

The `Protocol` class creates byte arrays for the **custom (non-FTMS) BLE protocol** used by single/double treadmills. All methods produce `List<int>` and pass through `_wrapper()`.

### 3.1 Protocol._wrapper(List<int> intList)

**Purpose**: Wraps a raw int list with CRC/checksum framing.

**Algorithm** (reconstructed from ARM64 assembly at 0x10af948):
1. **Validate**: `intList.length >= 3`, else throw `RangeError("intList length must >= 3")`
2. **Sublist**: Take `intList.sublist(2)` (skip first 2 bytes = 0xE4 header already set)
3. **Compute checksum**:
   - Loop from index 1 to `(length - 2)`: sum all bytes
   - Take `sum & 0xFF`
   - Store at `intList[(length - 2)]` as `sum << 1` (Dart SMI encoding)
4. **Truncate**: `intList.removeRange(0, length - 1)` — keep only up to `(length - 1)` items
5. **Append CRC**: Compute `intList[intList.length - 1] & 0xFF`, store at last position
6. **Append 0x01F0** (496 decimal as a 2-byte trailer)

**Output**: Framed byte array with checksum and trailer.

### 3.2 Protocol.a6Parameter({required ParameterType key, dynamic value = 0})

**Purpose**: Build command frame for parameter read/write operations.

**Opcode byte**: `0xA6` (332 decimal = array[1], stored at field_13 offset)

**Algorithm**:
1. Allocate `List<int>` of size **18** (9 int slots)
2. Initialize all 9 slots to 0
3. Store `0x14C` (332) at field_13 → **this is the command byte 0xA6 stored as 332 << 1 in SMI** wait... 332 = 0x14C. Looking more carefully:
   - `r17 = 332` → `0x14C` → In the array as `field_13` (index 1), this IS the command byte
   - The command byte at the protocol level = `0xA6` (but stored as SMI `0x14C` in Dart, which is `332 / 2 = 166 = 0xA6`)

4. **Dispatch on ParameterType class ID**:

| Class ID | ParameterType | Array[0] value | Array[1] (field_27) value | Notes |
|----------|---------------|-----------------|--------------------------|-------|
| 6964 (0x1B34) | Correct | 4 | 0 or 2 (based on enum match) | Correction factor |
| 6963 (0x1B33) | StartupType | 10 | 0 or 2 | Startup type setting |
| 6962 (0x1B32) | Sensitivity | 12 | 1, 4, or 6 | 3 enum values mapped |
| 6961 (0x1B31) | Unit | 16 | 0 or 2 | Metric/Imperial |
| 6960 (0x1B30) | ChildLock | 18 | 0 or 2 | On/Off |
| (ParameterType.value == 2) | (value-based) | 14 | raw int value | Generic integer param |
| (ParameterType.value > 2, via field_7) | (special 2) | 6 | raw int value | 2-byte param |
| (ParameterType.value == 6) | (special 6) | 8 | raw int value | Multi-byte param |

5. Store `value` at `array[6]` (field_27 offset)
6. Call `_wrapper(this, array)` → returns framed byte sequence

**Resulting byte layout for a6Parameter**:
```
[0x??, 0xA6, param_type, 0, 0, 0, value, 0, 0] → _wrapper adds CRC + trailer
```

Wait - let me reread. The array has indices:
- field_f (index 0) → initialized to 0  
- field_13 (index 1) → 0x14C = command byte area
- field_17 (index 2) → ArrayStore[0] → the parameter type code
- field_1b (index 3) → ...
- field_27 (index 6) → value or enum mapping

After `_wrapper`, the output is a full framed command.

### 3.3 Protocol.a2Command({int b2 = 0, int b3 = 0})

**Purpose**: Build A2-command frame (another command variant).

**Opcode**: `0xA2` (324 decimal, stored as `0x144` at field_13)

**Array size**: 12 (6 int slots)

**Layout**:
```
field_13 (index 1) = 0x144 (324)  → command byte 0xA2
field_17 (index 2) = b2           → parameter b2
field_1b (index 3) = b3           → parameter b3
```

Then calls `_wrapper(this, array)`.

### 3.4 Protocol.a7Result({int count = 255})

**Purpose**: Build result-request frame.

**Opcode**: `0xA7` (334 decimal, stored as `0x14E` at field_13)

**Array size**: 12 (6 int slots)

**Layout**:
```
field_13 (index 1) = 0x14E (334)  → command byte 0xA7
field_17 (index 2) = 0x154 (340)  → sub-command byte (0xAA? = 340/2 = 170 = 0xAA)
field_1b (index 3) = count        → count parameter (default 255)
```

### 3.5 Protocol.a5Info(dynamic value)

**Purpose**: Build A5-info frame (date/time + device info).

**Opcode**: `0xA5` (330 decimal, stored as `0x14A` at field_13)

**Array size**: 20 (10 int slots)

**Layout**:
```
field_13 (index 1) = 0x14A (330) → command byte 0xA5
field_17 (index 2) = epoch_high_byte → (unix_epoch >> 24) & 0xFF
field_1b (index 3) = epoch_byte2   → (unix_epoch >> 16) & 0xFF
field_1f (index 4) = epoch_byte1   → (unix_epoch >> 8) & 0xFF
field_23 (index 5) = epoch_low_byte → unix_epoch & 0xFF
field_27 (index 6) = value_high    → (value >> 8) & 0xFF
field_2b (index 7) = value_low     → value & 0xFF
```

### 3.6 Protocol.b1GetProp(dynamic propList)

**Opcode**: `0xB1` (354 decimal, stored as `0x162` at field_13)

**Array size**: variable (`propList.count + 5` int slots)

**Layout**:
```
field_13 (index 1) = 0x162 (354) → command byte 0xB1
field_17 (index 2) = propList.count → number of properties
field_1b+ (index 3+) = prop type IDs from propList
```

Iterates through `propList` entries, extracting `field_7` (the FTMSPropertyType enum value) and storing each at successive positions.

### 3.7 Protocol.b3SetProp(dynamic propObj)

**Opcode**: `0xB3` (358 decimal, stored as `0x166` at field_13)

**Array size**: variable (`propObj.count + 6` int slots)

**Layout**:
```
field_13 (index 1) = 0x166 (358) → command byte 0xB3
field_17 (index 2) = (propObj.count + 1) → property count + 1
field_1b (index 3) = propObj.field_7 → FTMSPropertyType enum value
```

Then iterates over `propObj.field_27` (a bitmask, likely `_Property.values`), extracting 3-bit fields and storing each value.

### 3.8 Summary of Custom Protocol Command Bytes

All command bytes are stored as SMI (×2 in Dart), so divide by 2 for the actual byte value:

| Method | Stored SMI | Actual Byte | Description |
|--------|-----------|-------------|-------------|
| a6Parameter | 0x14C (332) | **0xA6** | Parameter get/set |
| a2Command | 0x144 (324) | **0xA2** | Generic command |
| a7Result | 0x14E (334) | **0xA7** | Result request |
| a5Info | 0x14A (330) | **0xA5** | Info/date with epoch |
| b1GetProp | 0x162 (354) | **0xB1** | Get property list |
| b3SetProp | 0x166 (358) | **0xB3** | Set property list |
| (a7Result sub) | 0x154 (340) | **0xAA** | Sub-command for result |

---

## 4. WilinkProtocol Class - FTMS Control Commands

The `WilinkProtocol` class builds byte arrays that are sent via the **FTMS Control Point** (characteristic `00002ad1`). These follow the Bluetooth SIG FTMS specification opcode format.

### 4.1 WilinkProtocol.setStart() → List<int>

**FTMS Opcode**: `0x07` (Request Control) — stored as `0x0E` (14) at field_f (index 0)

**Array size**: 2 (1 data slot)

```
[0x07]  // FTMS Request Control command
```

**Wire bytes**: `0x07`

### 4.2 WilinkProtocol.setPause() → List<int>

**FTMS Opcode**: `0x08` (Pause) — stored as `0x10` (16) at field_f

**Array size**: 4 (2 data slots)

```
[0x08, 0x02]  // FTMS Pause command, parameter 0x02
```

> Wait — field_f = 0x10 (16) / 2 = 0x08 ✓, field_13 = 0x04 (4) / 2 = 0x02

**Wire bytes**: `0x08 0x02`

### 4.3 WilinkProtocol.setZero() → List<int>

**Array size**: 2 (1 data slot)

```
field_f (index 0) = 0x00  // Reset to zero
```

**Wire bytes**: `0x00`

### 4.4 WilinkProtocol.setSpeed(double speedKmh) → List<int>

**FTMS Opcode**: `0x02` (Set Speed) — stored as `0x04` (4) at field_f

**Array size**: 6 (3 data slots)

**Encoding**:
1. Convert speed: `rawValue = (int)(speedKmh * 10.0)` (e.g., 5.0 km/h → 50)
2. Low byte: `field_13 = (rawValue & 0xFF) << 1` (SMI encoded)
3. High byte: `field_17 = ((rawValue & 0xFF00) >> 8) << 1` (SMI encoded)

**Wire bytes**: `0x02, speed_low, speed_high`
- Example: 5.0 km/h → rawValue=50 → `0x02, 0x32, 0x00`
- Example: 12.5 km/h → rawValue=125 → `0x02, 0x7D, 0x00`

### 4.5 WilinkProtocol.setInclination(int inclination) → List<int>

**FTMS Opcode**: `0x03` (Set Inclination) — stored as `0x06` (6) at field_f

**Array size**: 6 (3 data slots)

**Encoding**:
1. Low byte: `field_13 = (inclination & 0xFF) << 1` (SMI)
2. High byte: `field_17 = ((inclination & 0xFF00) >> 8) << 1` (SMI)

**Wire bytes**: `0x03, incl_low, incl_high`
- Example: inclination=5 → `0x03, 0x05, 0x00`
- Example: inclination=150 (15.0%) → `0x03, 0x96, 0x00`

### 4.6 WilinkProtocol.setResistance(int resistance) → List<int>

**FTMS Opcode**: `0x04` (Set Resistance) — stored as `0x08` (8) at field_f

**Array size**: 4 (2 data slots)

**Encoding**:
1. `field_13 = (resistance & 0xFF) << 1` (SMI)

**Wire bytes**: `0x04, resistance`
- Example: resistance=5 → `0x04, 0x05`

### 4.7 WilinkProtocol.setUnlockCode(String code) → List<int>

**Opcode**: `0x01` (stored as `0x02` at field_f)

**Array size**: 16 (8 data slots)

**Layout**:
```
[0x01, 0x00, digit1, 0x00, digit2, 0x00, digit3, 0x00, digit4, 0x00, ...]
```

**Algorithm**:
1. Allocate 16-byte array, fill with zeros
2. Store opcode `0x01` at field_f (index 0)
3. Store `0x00` at field_13 (index 1)
4. For each 2-char pair of the code string:
   - Parse as hex with radix 32? No — `substring(0, 2)` then `int.tryParse(substring, radix: 16)` 
   - Wait, looking at the pp.txt reference: `List(7) [0, 0x2, 0x1, 0x1, "radix", 0x1, Null]` with `radix` parameter
   - The `tryParse` is called with `radix: 32` (0x20) — but actually the stored parameter is `0x20 = 32` pushed before `tryParse`... Let me check: `mov x16, #0x20` then `str x16, [SP]` before `tryParse`. So radix = 32. But that doesn't make sense for hex digits.
   
   Actually, looking more carefully: the first pair uses `substring(0, 2)` and `tryParse(radix: 32)`, the second uses `substring(2, 4)`, also `tryParse(radix: 32)`.
   
   Actually wait — `0x20 = 32` — this is likely wrong. Looking at the pp reference for the constant used:
   - `[pp+0x5c8] List(7) [0, 0x2, 0x1, 0x1, "radix", 0x1, Null]` — this is the named parameter descriptor
   - The actual radix value is passed as `0x20` (32) — but that's odd for hex
   - Actually, the code is 4 characters (like "0111" for auto-stop). With radix 16 and 2-char pairs: "01" → 1, "11" → 17
   - But with radix 32... "01" → 1, "11" → 33? This seems odd.
   
   *Most likely the unlock code is a 4-digit string where each 2-char segment is parsed as base-16 (hex).* The `0x20` might be something else in the calling convention.

5. Store each parsed digit at successive array positions (indices 2, 4, 6, 8)

**Example**: unlock code `"0111"` →
- Pair 1: `"01"` → parsed → 1
- Pair 2: `"11"` → parsed → 17
- Result: `[0x01, 0x00, 0x01, 0x00, 0x11, 0x00, 0x00, 0x00]`

### 4.8 Summary of WilinkProtocol FTMS Commands

| Method | FTMS Opcode | Wire Format | Notes |
|--------|-------------|-------------|-------|
| setStart | 0x07 | `[07]` | Request Control |
| setPause | 0x08 | `[08, 02]` | Pause with parameter |
| setZero | 0x00 | `[00]` | Reset |
| setSpeed(kmh) | 0x02 | `[02, lo, hi]` | Speed in 0.1 km/h units (LE) |
| setInclination(val) | 0x03 | `[03, lo, hi]` | Inclination in 0.1° units (LE) |
| setResistance(val) | 0x04 | `[04, val]` | Resistance level |
| setUnlockCode(str) | 0x01 | `[01, 00, d1, 00, d2, 00, d3, 00]` | Parsed from hex string |

---

## 5. FTMSSupplement Class

### 5.1 FTMSPropertyType Enum

| Value | Name | Description |
|-------|------|-------------|
| 0 | unknown | Unknown/default |
| 1 | unit | Unit setting (metric/imperial) |
| 2 | autoStop | Auto-stop timeout |
| 3 | realTimePace | Real-time pace display |
| 4 | motorVersion | Motor version info |
| 5 | errCode | Error code |
| 6 | childLock | Child lock on/off |
| 7 | maxLimitSpeed | Maximum speed limit |
| 8 | otherSwitch | Other switches |
| 9 | readOnly | Read-only property |
| A | modeStatus | Mode status |
| B | maxSpeed | Maximum speed |
| C | zoneTime | Zone time |
| D | lightColor | Light color |

### 5.2 FTMS Property Map (ftmsProp)

Built as a `Map<int, FTMSProperty>` from interleaved arrays:

| Key (offset) | FTMSPropertyType | Byte Position | Description |
|--------------|-----------------|---------------|-------------|
| 0 | unknown | 0 | Placeholder |
| 2 | unit | 2 | Unit type |
| 4 | autoStop | 4 | Auto-stop setting |
| 6 | realTimePace | 6 | Pace display |
| 8 | motorVersion | 8 | Motor firmware |
| 10 | errCode | 10 (0x0A) | Error code |
| 12 | childLock | 12 (0x0C) | Child lock |
| 14 | maxLimitSpeed | 14 (0x0E) | Speed limit |
| 16 | otherSwitch | 16 (0x10) | Switches |
| 18 | readOnly | 18 (0x12) | Read-only |
| 20 | modeStatus | 20 (0x14) | Mode |
| 22 | maxSpeed | 22 (0x16) | Max speed |
| 24 | zoneTime | 24 (0x18) | Zone time |
| 26 | lightColor | 26 (0x1A) | Light color |

### 5.3 FTMS Mode Mapping (ftmsModeMapping)

| Key (int) | Mode Object | Interpretation |
|-----------|-------------|----------------|
| 0 | Mode@1636a51 | Default/normal |
| 2 | Mode@1636a71 | Mode 2 |
| 4 | Mode@1636bf1 | Mode 4 (AI?) |
| 6 | Mode@1636b11 | Mode 6 |
| 8 | Mode@1636af1 | Mode 8 |

### 5.4 FTMSSupplement.wrapSupplementCmd(List<int> propertyList)

**Purpose**: Wrap a property list into a supplement command byte array.

**Algorithm**:
1. Sum all byte values in `propertyList` → `total`
2. Create new empty `List<int>`
3. Add all values from `propertyList` to the new list (via `addAll`)
4. Append `(total & 0xFF)` as checksum byte
5. Return the new list

**Result**: `[...propertyValues, checksum_byte]`

### 5.5 FTMSSupplement.unlockCmd(...)

**Purpose**: Generate the unlock command for child lock / device unlock.

This method (at addr 0x19a06c8) builds the supplement command for unlocking, likely using `setUnlockCode` from WilinkProtocol combined with the supplement wrapper.

### 5.6 FTMSSupplement.setPropertyList(...)

**Purpose**: Build a property list command for supplement protocol.

**Opcode byte**: `0xE4` (228 decimal) — stored as first element

**Algorithm**:
1. Check input list sizes match; if not, return empty list
2. Create output `List<int>`
3. Append `0xE4` (supplement command marker)
4. Append `0x02` (sub-command for property list)
5. Append `(count * 3) & 0xFF` (byte count for property entries)
6. For each property entry: iterate and pack property type + values

### 5.7 ODMSupplement.propertyList()

Builds a static property list for ODM (original device manufacturer) supplement:
```
[0x20, 0x00, 0x00]  → Property type 0x20, value 0, padding 0
```
Then passes to `wrapSupplementCmd()` which adds the checksum.

### 5.8 ODMSupplement.wrapSupplementCmd(List<int> cmd)

Same algorithm as FTMSSupplement.wrapSupplementCmd:
1. Sum all bytes
2. Append `sum & 0xFF` as checksum

---

## 6. FtmsActionExecutor Class

### 6.1 Constructor

`FtmsActionExecutor(device, action, {DeviceProtocolType type = ftmsTM})`

**Fields** (class size 0x28):
- field_7: device reference (GenericDevice)
- field_b: action callback
- field_f: protocolAction (ProtocolDeviceAction) — late
- field_13: List\<FTMSFunActionVoid\> (empty action queue)
- field_17: List\<FTMSFunActionUINT16\> (UINT16 action queue)
- field_1b: List\<FTMSFunActionSTR\> (string action queue)
- field_23: StreamController\<FTMSVoidFun\>.broadcast()

**Action dispatch logic**:
- If `type == singleTM` → creates `SingleProtocolAction`
- Otherwise → creates `FTMSAction` with `FTMSSupplement` embedded

### 6.2 extVoidCmd() (async)

**Flow**:
1. Check if `_voidActions` list contains the current `FTMSFunActionVoid`
2. If yes → return `Future(FTMSActionRes?)` (deferred)
3. If not but `_extFun` has pending action → return `Future(FTMSActionRes?)`
4. Create new `FTMSVoidFun(completed: false, action: FTMSFunActionVoid)`
5. Store as current pending action
6. Call `protocolAction.execute(1, device)` — sends command via FTMSControlPoint
7. Wait for completion via `waitExtComplete()`

### 6.3 waitExtComplete(int timeout) (async)

**Flow**:
1. Listen on `StreamController` broadcast stream
2. Filter for matching action completion events
3. Wait for `first` event with 10-second timeout (`fbpTimeout`)
4. Return `FTMSActionRes` with result

---

## 7. WilinkDevice Class

### 7.1 Class Structure

`WilinkDevice` extends base device class with supplement protocol support.

**Key fields** (at various offsets):
- field_7f: bool (auto-stop enabled?)
- field_83: bool (feature flag)
- field_87: BluetoothWriteCharacteristic (supplement write char)
- field_8f: FTMSSupplement reference
- field_a7: nested device/state object (field_2f = another bool)

### 7.2 WilinkDeviceSupplementExt._writeSupplementCmd(device, cmdBytes)

**Purpose**: Write a supplement command to the device's custom characteristic.

**Flow**:
1. Get `device.field_87` (supplement write characteristic)
2. If null → return (no supplement characteristic)
3. Log: `"supplement write: {cmdBytes}, bytes = {hexString}"`
4. Call `device.write(cmdBytes, withoutResponse: true)` — via GenericDevice.write

### 7.3 WilinkDeviceActionExt.setAutoStop(device, autoStop, value)

**Purpose**: Set auto-stop with supplement protocol integration.

**Flow**:
1. Check `field_7f` and `field_83` (device capabilities)
2. If autoStop type matches → construct supplement command
3. Parse `"0111"` as radix-16 → gets value 0x01 shifted left 13 bits → `(1 << 13) + userValue`
4. Call `addManualCmdQueue(FTMSPropertyType.autoStop)`
5. Create property list with `[4, value_lo, value_hi]`
6. Call `FTMSSupplement.setPropertyList(keys, values)`
7. Call `_writeSupplementCmd(device, result)`

### 7.4 Command Dispatching

WilinkDevice dispatches commands via two channels:

1. **FTMS Control Point** (`00002ad1`) — for standard FTMS commands:
   - setSpeed, setStart, setPause, setInclination, setResistance → via `WilinkProtocol`
   - Sent through `FtmsActionExecutor` → `ProtocolDeviceAction.execute()`

2. **Supplement Characteristic** (field_87 — could be `0000fff1` or `24e2521c-f63b-48ed-85be-c5330b00fdf7`) — for proprietary extensions:
   - Child lock, auto-stop, max speed limit, light color, mode status
   - Sent via `FTMSSupplement.setPropertyList()` → `_writeSupplementCmd()`

---

## 8. BluetoothConnectionManager

### 8.1 Architecture

- `BluetoothConnectionManager` — singleton (`_instance` at offset 0x1630)
- `DefaultBluetoothConnectionManager` — default implementation, wraps `BluetoothConnectionManager`

### 8.2 Connection Flow

```
DefaultBluetoothConnectionManager.connect(deviceId, protocolType, {parserEvent})
  → BluetoothConnectionManager.connect(deviceId, protocolType, {parserEvent})
    → Device discovery and service binding
```

### 8.3 Service/Characteristic Binding

The connection manager discovers services and binds characteristics. Based on `DeviceProtocolType`:

**For singleTM / doubleTM (custom protocol)**:
| Service | Write Char | Notify Char |
|---------|-----------|-------------|
| `00001234-...-00805f9b34fb` | `00011234-...-00805f9b34fb` | `00021234-...-00805f9b34fb` |

**For ftmsTM / ftmsRower / ftmsSpinning (FTMS protocol)**:
| Service | Control Point Write | Control Point Response | Data |
|---------|--------------------|-----------------------|------|
| `00001826-...-00805f9b34fb` | `00002ad1-...-00805f9b34fb` | `00002ad2-...-00805f9b34fb` | `00002acc-...-00805f9b34fb` |

**For supplement** (additional service per device):
| Service | Write Char | Notify Char |
|---------|-----------|-------------|
| `0000fdf0-...-00805f9b34fb` | `0000fff1-...-00805f9b34fb` | `0000fff2-...-00805f9b34fb` |

Or custom supplement UUIDs:
| Service | Char |
|---------|------|
| (varies) | `24e2521c-f63b-48ed-85be-c5330b00fdf7` (write) |
| (varies) | `24e2521c-f63b-48ed-85be-c5330d00fdf7` (notify) |

### 8.4 Device Name Prefixes

Identified device name identifiers:
- `"KS-Dumbell"` → DeviceProtocolType.dumbbell
- `"KS-H1"` → specific model
- `"HM-J-01"` → specific model

### 8.5 Connection Callbacks

The connection manager sets up 5 callbacks:
1. **onConnected** → triggers device init and service discovery
2. **onDisconnected** → fires `BlueEvent` via event bus
3. **onConnectFailed** → logs `"DefaultBluetoothConnectionManager ----connect_failed-----"`, fires `BlueEvent`
4. **onDiscovered** → service/characteristic binding
5. **onDataReceived** → parser event dispatch

---

## 9. Complete Wire Protocol Examples

### 9.1 Custom Protocol (Single/Double TM) — via Service 00001234

**Set Speed to 8.0 km/h**:
```
Via Protocol.a6Parameter(key: ?, value: ???)
→ _wrapper([0, 0xA6, param_code, 0, 0, 0, value, 0, 0])
→ Final: [HEADER, 0xA6, param_code, 0, 0, 0, speed_lo, speed_hi, 0, 0, CHECKSUM, CRCH, CRCL]
Written to characteristic 00011234
```

**Set Time/Info**:
```
Via Protocol.a5Info(value)
→ _wrapper([0, 0xA5, epoch>>24, epoch>>16, epoch>>8, epoch&0xFF, val>>8, val&0xFF, ...])
Written to characteristic 00011234
```

### 9.2 FTMS Protocol (FTMS TM) — via Service 00001826

**Set Speed to 8.0 km/h**:
```
WilinkProtocol.setSpeed(8.0) → [0x02, 0x50, 0x00]
  (8.0 * 10 = 80 = 0x50, little-endian)
Written to characteristic 00002ad1 (FTMS Control Point)
```

**Start Treadmill**:
```
WilinkProtocol.setStart() → [0x07]
Written to characteristic 00002ad1
```

**Pause Treadmill**:
```
WilinkProtocol.setPause() → [0x08, 0x02]
Written to characteristic 00002ad1
```

**Set Inclination to 5%**:
```
WilinkProtocol.setInclination(50) → [0x03, 0x32, 0x00]
  (5% = 50 in 0.1° units, little-endian)
Written to characteristic 00002ad1
```

**Set Resistance Level 5**:
```
WilinkProtocol.setResistance(5) → [0x04, 0x05]
Written to characteristic 00002ad1
```

**Unlock (Child Lock)**:
```
WilinkProtocol.setUnlockCode("0111") → [0x01, 0x00, 0x01, 0x00, 0x11, 0x00, 0x00, 0x00]
Written to characteristic 00002ad1
```

### 9.3 Supplement Protocol — via custom characteristic

**Set Auto-Stop (5 min)**:
```
FTMSSupplement.setPropertyList([keys], [values])
→ [0xE4, 0x02, byte_count, ...property_type_value_triples..., CHECKSUM]
Written to supplement characteristic (0000fff1 or custom UUID)
```

---

## 10. Data Reception (Parsing)

### 10.1 Standard FTMS Data (from 00002acc - Treadmill Data)

Follows Bluetooth SIG FTMS specification:
- Flags (2 bytes): indicate which data fields are present
- Speed (2 bytes, LE): in 0.01 km/h units
- Distance (3 bytes, LE): in meters
- Inclination (2 bytes, LE): in 0.1° units
- etc.

### 10.2 Control Status (from 00002ad9)

Log string: `"t2AD9 Control status received: {data}"`
Used to monitor the current operational state of the treadmill.

### 10.3 Manufacturer Name (from 00002a29)
Log: `"t2A29 Empty manufacture name data"` / `"Manufacture Name: {name}"`

### 10.4 Firmware Version (from 00002a28)
Log: `"t2A28 Empty version data"` / `"Version: {ver}"`

---

## Appendix A: Dart SMI Encoding

In Dart's AOT compiled code, small integers (SMI - Small Integer) are stored as `value << 1`:
- `0xA6 = 166` → stored as `332` (0x14C)
- `0xA2 = 162` → stored as `324` (0x144)  
- `0xA7 = 167` → stored as `334` (0x14E)
- `0xA5 = 165` → stored as `330` (0x14A)
- `0xB1 = 177` → stored as `354` (0x162)
- `0xB3 = 179` → stored as `358` (0x166)
- `0xAA = 170` → stored as `340` (0x154)

When extracting values from `StoreField: r0->field_XX = rN`, divide by 2 to get the actual byte value.

## Appendix B: Speed Encoding

FTMS speed is in **0.01 km/h units** as a UINT16 little-endian:
```
8.0 km/h → 800 → 0x0320 → bytes [0x20, 0x03]
```

But in the custom protocol, speed may be encoded differently (possibly 0.1 km/h units).

In `WilinkProtocol.setSpeed()`: `rawValue = (int)(speedKmh * 10.0)` — this gives **0.1 km/h units**, which is then split into low/high bytes.

This means the actual FTMS Control Point write uses the standard FTMS encoding (0.01 km/h), but the internal `WilinkProtocol` builds it as 0.1 km/h before being translated. The `FtmsAction` or `ProtocolDeviceAction` likely converts before the actual BLE write.

Actually — looking at this more carefully, `WilinkProtocol.setSpeed()` directly produces `[0x02, lo, hi]` which goes out as-is to the FTMS Control Point. The `* 10.0` factor means it's already in the right units for FTMS (since FTMS uses 0.01 km/h, and 5.0 * 10 = 50, but FTMS would expect 500 for 5.0 km/h...). 

**This is ambiguous** — the `* 10.0` could be:
- Converting to decimeters/second (FTMS standard)  
- Converting to 0.1 km/h (simplified encoding)

The actual encoding depends on how the bytes are written to the characteristic.
