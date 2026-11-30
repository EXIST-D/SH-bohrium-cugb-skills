# Source map

Every drawn entity, relation, mark and claim with the source text it was drawn from.

- **node s  [device] 'Temperature sensors'**
  - `E002.2` (p.1): The edge layer contains temperature sensors and a gateway.
- **node g  [device] 'Gateway'**
  - `E002.2` (p.1): The edge layer contains temperature sensors and a gateway.
- **node db  [process] 'Time-series database'**
  - `E002.3` (p.1): The cloud layer contains a time-series database and an analytics service.
- **node an  [process] 'Analytics service'**
  - `E002.3` (p.1): The cloud layer contains a time-series database and an analytics service.
- **node op  [result] 'Operator'**
  - `E003.3` (p.1): The analytics service reads the time-series database and sends alerts to the operator.
- **edge a  s -flows-> g**  FLAGS: warn RELATION_NOT_STATED
  - `E003.1` (p.1): Temperature sensors send readings to the gateway.
- **edge b  g -flows-> db**  FLAGS: warn RELATION_NOT_STATED
  - `E003.2` (p.1): The gateway uploads the readings to the time-series database.
- **edge c  db -flows-> an**  FLAGS: warn RELATION_NOT_STATED
  - `E003.3` (p.1): The analytics service reads the time-series database and sends alerts to the operator.
- **edge d  an -flows-> op**  FLAGS: warn RELATION_NOT_STATED
  - `E003.3` (p.1): The analytics service reads the time-series database and sends alerts to the operator.
- **group platform**
  - `E002.1` (p.1): The monitoring platform consists of an edge layer and a cloud layer.
- **group edge**
  - `E002.1` (p.1): The monitoring platform consists of an edge layer and a cloud layer.
- **group cloud**
  - `E002.1` (p.1): The monitoring platform consists of an edge layer and a cloud layer.
