# ProStreet → FlatOut 2 car converter

Конвертер машин NFS ProStreet (GEOMETRY.BIN + TEXTURES.BIN) в папку машины FlatOut 2 (body.bgm v0x20000, crash.dat, TGA/DDS, ini).

## Запуск
    pip install numpy pillow
    python3 convert.py --ps <папка_ProStreet_авто> --donor <FO2 car_1> --out <выходная_папка> [--color 200,30,30] [--keep-ao]
Опции: --kit, --lod, --front-axle-x/--rear-axle-x/--track-front/--track-rear/--wheel-z (ручная геометрия колёс),
--seat-x/y/z, --no-seats, --no-spoiler, --no-engine, --no-donor-parts, --crash flat|crumple.

## Что делает
* Распаковка JDLZ/HUFF/RAWW, разбор GEOMETRY.BIN (вершины int16/3277, UV, нормали) и TEXTURES.BIN (DXT → TGA).
* Оси: ProStreet (+X вперёд, +Y влево, +Z вверх) → FO2 (+Z вперёд, +Y вверх, X вправо); обмотка треугольников сохранена как у донора.
* Детали → модели FO2: body, hood, trunk, door_l/r, part_N_* (бамперы, крылья, зеркала, фары, спойлер), engine_1, body_shadow (LOD D).
* По workflow-документу репозитория: тормоза и суппорты (wheelhub_xx) остаются от исходной машины (опция --donor-brakes берёт тормоза донора FO2), шины и водитель ProStreet не экспортируются.
* conversion_report.json / CONVERSION_REPORT.txt: решение по КАЖДОЙ детали (keep / skip / review manually) и список эвристик и подстановок.
* Подвески, амортизаторы, руль берутся у донора и сдвигаются под колёса. Шины — стандартные модели игры (placeholder_tire_*).
* Dummy-объекты (шарниры, фонари, выхлоп, колёса) — вращение от донора, позиции вычислены по геометрии.
* crash.dat (flat или процедурный «смятый» вариант), body.ini, camera.ini, panels.ini, lights.ini, tires.ini, skin1-5/skinai1 DDS (DXT3 с mip-уровнями).

## Ограничения (честно)
* Базовой текстуры краски в ProStreet нет — скины генерируются однотонными; их надо нарисовать по UV вручную.
* В ProStreet нет маркеров колёс/сидений: оси колёс подбираются по вырезам арок, сиденья ставятся эвристически (меняются опциями).
* Реальных данных повреждений нет — crash.dat процедурный.
* flatout2.db (формат PDB) не модифицируется: структура записи авто не расшифрована полностью. Новую машину нужно добавить вручную (клонировать запись существующей, указать data/Cars/Car_N/) или через DB-редактор.
* Результат проверен чтением обратно и ортогональными рендерами, в самой игре не запускался.

## Тест
    python3 -I tests/test_output.py <папка_результата>
Проверяет круговой тест BGM, индексы, текстуры, crash.dat. Это структурная проверка, не проверка в игре.

## Новое
* `nfshash.py` + `data/ucgt_*.txt` (списки имён текстур из UCGT, автор NI240SX): хеши текстур NFS переводятся в имена (201 из 210 слотов R32), группа краски определяется по текстуре `<CAR>_SKIN1`.
* `fo2db/pdb.py`: чтение и запись flatout2.db. Проверено побайтовым совпадением: `python3 -I fo2db/test_roundtrip.py flatout2.db`.

## Добавление машины в flatout2.db (fo2db/cars.py)
    from pdb import PDB; from cars import add_car
    db = PDB.load('flatout2.db')
    add_car(db, 'root/Data/Cars/Amateur/Car01', 'Amateur', 'Имя', 'data/Cars/Car_46/', price=15000,
            overrides={'Engine': {'PeakPower': [150.0, 200.0]}, 'Gearbox': {'NumGears': 6}}, tires={'MeshId': 100, 'SkinId': 100})
    open('flatout2_new.db', 'wb').write(db.dump())
Клонирует узлы машины и Body/Engine/Gearbox/Suspension/Tires, регистрирует в FlatOut2/Cars, пересчитывает все ссылки. Тест: `python3 -I fo2db/test_addcar.py flatout2.db out.db`.
НЕ проверено в игре: нужен FlatOut2CarLimitAdjuster (max_cars), возможно ещё записи профиля/разблокировок. Всегда работайте с копией базы.

## Alpha: единый запуск (pipeline.py)

Исходные модели: NFS Undercover (проверено на R32) и ProStreet (формат очень похож, но **не проверялся**; нужен образец).

```
python3 pipeline.py --ps <папка NFS-машины> --donor <папка машины FO2, например car_1> \
    --spec tests/r32_spec.json --db flatout2.db --reg optics_registry --out result
```
Результат в `result/`: папка машины (`data/cars/car_NN`), `data/cars/shared` (колёса `tire_<MeshId>.bgm` и `tire_<SkinId>.dds`,
атлас оптики `lights*.dds`), `flatout2.db` с новой машиной и `PIPELINE_REPORT.txt` (что решено, что заменено, что проверить вручную).
Реестр оптики (`--reg`) сохраняется между запусками: старые машины не сдвигаются.

Описание реальной машины (`--spec`): класс, привод, число передач, мощность, момент, обороты, масса, максимальная скорость.
Параметры положения: `--ride-height` (колёса ниже кузова, по умолчанию 0), а через `--convert-args` любые ключи `convert.py`
(`--wheel-z`, `--track-front`, `--front-axle-x` ...).

### Ограничения альфы (честно)
- Ничего не проверялось в игре.
- Оптика: атлас `lights*.dds` создаётся, но UV фар и задних огней в `body.bgm` ещё не перепривязаны к его ячейкам
  (в папке машины лежит `lights.tga` донора: если игра берёт его раньше общего, будет текстура донора).
- Текстура колёс `tire_NN.dds` плоская (общих текстур NFS нет). Скины кузова одноцветные.
- Параметры БД подобраны эвристикой.

## Пакетный режим + GUI (alpha)
    vs batch scan --in <папка с NFS-машинами> --work <рабочая папка> --donor <FO2 car_1>
    vs studio --work <рабочая папка> --donor <FO2 car_1> --db flatout2.db --out <куда экспорт>
Студия показывает очередь машин (уверенность, статус), 3D-превью, ползунки колёс, параметры машины, кнопки «принять / на доработку / отклонить» и «экспорт принятых». Экспорт = колёса, общая оптика, запись в flatout2.db (слот выбирается по классу, `--replace`). Не проверено в игре.
