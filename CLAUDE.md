# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Українізуєте гру — працюйте за скілом `skill/SKILL.md`. Цей файл потрібен лише тоді, коли змінюєте самі інструменти: `studio/`, `skill/`, `tools/`, setup.

## Команди

```
setup.bat                                       # venv_uk + requirements.txt, посилання ~/.claude/skills/ukrainizer -> skill\, pyright (якщо є npm), check_env
venv_uk\Scripts\python -I tools\check_env.py    # перевірка середовища: таблиця OK/XX, код виходу 1, якщо чогось бракує
studio\start_studio.bat                         # Studio у вікні Edge --app на http://127.0.0.1:8765
venv_uk\Scripts\python -I studio\studio.py --no-window --port 8799   # Studio для розробки, без вікна
venv_uk\Scripts\python -I tools\selftest.py   # тест запису правок: Studio save_row + pipeline merge/apply/split
```

Єдиний тест — `tools/selftest.py` (лише стандартна бібліотека; запускати після змін у `save_row` чи `pipeline.py`). Лінтера немає, Python-помилки показує плагін pyright-lsp (`.claude/settings.json`). Правки Studio перевіряйте на живій сторінці у вікні шириною 1024 і 1440 px. Скрипти скіла мають CLI; як ними користуватися, написано в docstring на початку кожного.

## Як усе пов'язано

- **Репо = робоча тека.** README і скіл розраховують на `D:\UKRAINIZER`. Проєкти ігор — це сусідні теки `<Назва>_UA` у корені репо. Studio бере корінь як батьківську теку `studio/` (`ROOT`), тож працює з будь-якого шляху. `.gitignore` пропускає лише перелічене: нова тека чи файл у корені потрапить у git тільки після рядка `!/назва`.
- **Скіл** (`skill/`) — це процес українізації для Claude: розвідка → тестовий мод → глосарій → переклад (паралельні помічники) → редактура → коректура → рід → збірка → реліз → хотфікси. Конвеєр `skill/scripts/pipeline.py` працює з текою проєкту: `units.json` → `batches/` → `out/` → `translation_uk.json`; правки рецензентів ідуть в `overrides.json` + `rules.py`.
- **ЇҐЄ Studio** (`studio/studio.py` + один `index.html`) — лише стандартна бібліотека Python. Studio нічого не перекладає. Вона читає теки проєктів (`project.json`, `units.json`, `translation_uk.json`, `review_out/`, `proof_out/`, `gender_out/`, `release/`, `release_history/`, `status.json` від скіла) і журнали Claude Code `~/.claude/projects/*/*.jsonl` (жива активність, витрати). Для своїх дій вона копіює готову команду, яку треба вставити в Claude.
- **Спільний код Studio і скіла, без копій.** Studio імпортує `skill/scripts/pipeline.py` як `PL` (атомарний запис JSON `PL.save` і шаблон міток `PL.PH`) та `release_snapshot.py` (`rs()`), бере регекси русизмів з `rusisms.py`, а `spell_worker.py` (живе у `venv_uk`, бо потребує pymorphy3) читає STOP-список з `spellcheck_uk.py`. Змінюєте ці скрипти — перевірте й Studio.
- **Правка рядка в редакторі** записується спершу в `overrides.json`, потім у `translation_uk.json` у його ж форматі (dict або list) і в журнал `studio_edits.jsonl`. Журнал показує, які правки ще не потрапили в збірку, а при хотфіксі відділяє «ваші правки» від правок Claude. `overrides.json` (dict або список `{id, uk, why}`) — останнє слово: `merge` і `apply` накладають його після всього, і після `rules.py` теж. Пошкоджений `overrides.json` Studio не перезаписує, а відмовляє зі збереженням.
- **Версії модів:** `release_history/v<версія>.json` — знімок рядків, з якими вийшла версія. Хотфікс додає +1 до останнього числа (`next_version`), велика переробка — `next_major`. Історія й «Що нового» в Studio будуються з цих знімків.
- **Сервер Studio** слухає лише 127.0.0.1. Кожен API-запит несе токен цього запуску (`__TOKEN__` у сторінці → `X-Token`). Дані кешуються через `cached(key, mtime(...), fn)` за часом зміни файлів. Процес завершується сам, коли вікно закрито (ping / `api/bye`). Друга копія на тому ж порту лише відкриває вікно першої.

## Пастки

- Скрипти запускаються як `python -I`, а він ігнорує `PYTHONIOENCODING`. Тому кожен скрипт сам робить `sys.stdout.reconfigure(encoding='utf-8')`.
- `.bat` і `.ps1` зберігаються з CRLF (`.gitattributes`). `setup.ps1` — UTF-8 **з BOM**: без нього Windows PowerShell 5.1 читає українські рядки як ANSI.
- Новий Python-пакет для скриптів — у `requirements.txt` з версією (його ставить `setup.bat` у `venv_uk`). Сама Studio лишається на стандартній бібліотеці.
- Studio знаходить Steam через реєстр (`steam_root`), а ігри — через `libraryfolders.vdf`, бо Steam може стояти на будь-якому диску.

## Реліз інструментів

- Кожна зміна, яку користувачі отримають через `git pull`, — новий розділ угорі `CHANGELOG.md`: `## X.Y.Z — РРРР-ММ-ДД` і пункти людською мовою про те, що змінилося для користувача. Виправлення — +0.0.1, нова можливість — +0.1.0, +1.0.0 — лише за словом власника. Номер версії більше ніде не пишемо: Studio читає його з `CHANGELOG.md` і раз на 6 годин порівнює з `origin/HEAD`, щоб показати кнопку «Оновлення».
- Після пушу в main — тег: `git tag -a vX.Y.Z -m "X.Y.Z"; git push origin vX.Y.Z`.
