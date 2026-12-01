# Source map

Every drawn entity, relation, mark and claim with the source text it was drawn from.

- **node s  [device] 'Temperature sensors'**
  - `E002.2` (p.1): The edge layer contains temperature sensors and a gateway.
  - `E003.1` (p.1): Temperature sensors send readings to the gateway.
- **node g  [device] 'Gateway'**
  - `E002.2` (p.1): The edge layer contains temperature sensors and a gateway.
  - `E003.1` (p.1): Temperature sensors send readings to the gateway.
  - `E003.2` (p.1): The gateway uploads the readings to the time-series database.
- **node db  [process] 'Time-series database'**
  - `E002.3` (p.1): The cloud layer contains a time-series database and an analytics service.
  - `E003.2` (p.1): The gateway uploads the readings to the time-series database.
  - `E003.3` (p.1): The analytics service reads the time-series database and sends alerts to the operator.
- **node an  [process] 'Analytics service'**
  - `E002.3` (p.1): The cloud layer contains a time-series database and an analytics service.
  - `E003.3` (p.1): The analytics service reads the time-series database and sends alerts to the operator.
- **node op  [result] 'Operator'**
  - `E003.3` (p.1): The analytics service reads the time-series database and sends alerts to the operator.
- **edge e_s_g  s -flows-> g**
  - `E003.1` (p.1): Temperature sensors send readings to the gateway.
- **edge e_g_db  g -flows-> db**
  - `E003.2` (p.1): The gateway uploads the readings to the time-series database.
- **edge e_db_an  db -flows-> an**
  - `E003.3` (p.1): The analytics service reads the time-series database and sends alerts to the operator.
- **edge e_an_op  an -flows-> op**
  - `E003.3` (p.1): The analytics service reads the time-series database and sends alerts to the operator.
- **group platform**
  - `E002.1` (p.1): The monitoring platform consists of an edge layer and a cloud layer.
- **group edge**
  - `E002.1` (p.1): The monitoring platform consists of an edge layer and a cloud layer.
- **group cloud**
  - `E002.1` (p.1): The monitoring platform consists of an edge layer and a cloud layer.
