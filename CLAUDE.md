# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Українізуєте гру — працюйте за скілом `skill/SKILL.md`. Цей файл потрібен лише тоді, коли змінюєте самі інструменти: `studio/`, `skill/`, `tools/`, setup.

## Команди

```
setup.bat                                       # venv_uk + requirements.txt, посилання ~/.claude/skills/ukrainizer -> skill\, pyright (якщо є npm), check_env
venv_uk\Scripts\python -I tools\check_env.py    # перевірка середовища: таблиця OK/XX, код виходу 1, якщо чогось бракує
studio\start_studio.bat                         # Studio на http://127.0.0.1:8765 у вікні studio\shell\bin\StudioShell.exe (інакше Edge --app)
powershell -File studio\shell\build.ps1         # перезібрати вікно після змін у StudioShell.cs
venv_uk\Scripts\python -I studio\studio.py --no-window --port 8799   # Studio для розробки, без вікна
venv_uk\Scripts\python -I tools\selftest.py   # тест: save_row, pipeline merge/apply/split, хук Claude, ConPTY
```

Тести: `tools/selftest.py` (запускати після змін у `save_row` чи `pipeline.py`) і `tools/uitest.py` (сторінка в Edge без вікна, на вигаданому проєкті; запускати після змін у `index.html` чи `studio.py`; `--shots ТЕКА` зберігає знімки). Обидва — лише стандартна бібліотека. Лінтера немає, Python-помилки показує плагін pyright-lsp (`.claude/settings.json`). Правки Studio перевіряйте на живій сторінці у вікні шириною 1024 і 1440 px. Скрипти скіла мають CLI; як ними користуватися, написано в docstring на початку кожного.

## Як усе пов'язано

- **Репо = робоча тека.** README і скіл розраховують на `D:\UKRAINIZER`. Проєкти ігор — теки `games/<Назва>_UA`; проєкти в самому корені (до 0.6.4) Studio теж бачить (`project_path`), нові створює лише в `games/`. Скрипти проєктів беруть скіл із `~/.claude/skills/ukrainizer/scripts`, а не відносним шляхом. Studio бере корінь як батьківську теку `studio/` (`ROOT`), тож працює з будь-якого шляху. `.gitignore` пропускає лише перелічене: нова тека чи файл у корені потрапить у git тільки після рядка `!/назва`.
- **Скіл** (`skill/`) — це процес українізації для Claude: аналіз гри → тестовий мод → глосарій → переклад (паралельні помічники) → редактура → коректура → рід → збірка → реліз → хотфікси. Конвеєр `skill/scripts/pipeline.py` працює з текою проєкту: `units.json` → `batches/` → `out/` → `translation_uk.json`; правки рецензентів ідуть в `overrides.json` + `rules.py`.
- **ЇҐЄ Studio** (`studio/studio.py` + один `index.html`) — лише стандартна бібліотека Python. Studio нічого не перекладає. Вона читає теки проєктів (`project.json`, `units.json`, `translation_uk.json`, `review_out/`, `proof_out/`, `gender_out/`, `release/`, `release_history/`, `import/`, `imported_uk.json`, `status.json` від скіла) і журнали Claude Code `~/.claude/projects/*/*.jsonl` (жива активність, витрати). Свої завдання (реліз, хотфікс, перезбирання) вона віддає Claude, запускаючи його у вкладці «Claude» з готовим запитом (`claudeTask` → `/api/term/start` з `prompt`).
- **Спільний код Studio і скіла, без копій.** Studio імпортує `skill/scripts/pipeline.py` як `PL` (атомарний запис JSON `PL.save` і шаблон міток `PL.PH`) та `release_snapshot.py` (`rs()`), бере регекси русизмів з `rusisms.py`, а `spell_worker.py` (живе у `venv_uk`, бо потребує pymorphy3) читає STOP-список з `spellcheck_uk.py`. Змінюєте ці скрипти — перевірте й Studio.
- **Один етап — одна сесія.** Інструкції етапів — `skill/stages/*.md`, `SKILL.md` тримає лише спільне й таблицю сесій. `skill/scripts/session.py end` пише в теку проєкту `session.json` (`next`: етап, що зроблено, що вирішити); Studio (`next_session`) показує кнопку «Почати сесію «…»» в «Огляді» й на вкладці «Claude» і додає це в бриф; `session.py start` кнопку прибирає. Новий етап — рядок у `STAGES` і файл у `stages/`.
- **Формат проєкту.** Нові проєкти мають у `project.json` `"format": 1`: опис і перевірка — `skill/scripts/project.py` (`check`), Studio показує знайдене в «Огляді» (`health`). Без `format` — старий проєкт: не перевіряється, читається в усіх колишніх варіантах (`tr_path`, `units_path`, dict/list) — цей код не прибирати.
- **Правка рядка в редакторі** записується спершу в `overrides.json`, потім у `translation_uk.json` у його ж форматі (dict або list) і в журнал `studio_edits.jsonl`. Журнал показує, які правки ще не потрапили в збірку, а при хотфіксі відділяє «ваші правки» від правок Claude. `overrides.json` (dict або список `{id, uk, why}`) — останнє слово: `merge` і `apply` накладають його після всього, і після `rules.py` теж. Пошкоджений `overrides.json` Studio не перезаписує, а відмовляє зі збереженням.
- **Чужа готова локалізація:** Studio копіює файли, обрані в її власному вікні вибору (`_picked`; інших шляхів зі сторінки не бере), у `<проєкт>/import/<назва>/` і дописує джерело в `import/import.json`, потім віддає Claude завдання (`import_prompt`). Рядки витягає Claude: `ue_locres.py dump` / свій розбір → `import_l10n.py` → `imported_uk.json` (чужий текст як є, точка відліку для фільтра «Змінені після імпорту» та історії рядка) + `import_report.json`. `pipeline.py merge` бере `imported_uk.json` за основу, `batches --missing` дає перекладачам лише відсутнє.
- **Версії модів:** `release_history/v<версія>.json` — знімок рядків, з якими вийшла версія. Хотфікс додає +1 до останнього числа (`next_version`), велика переробка — `next_major`. Історія й «Що нового» в Studio будуються з цих знімків.
- **Оновлення сторінки.** Раз на 4 с сторінка питає `/api/activity_all` (стан і статус усіх проєктів) і `/api/activity` відкритого: там етапи, активність Claude і `ver` (`data_version()`: час зміни файлів перекладу, перевірок, імпорту, релізу). `ver` не такий, як у `DET` — «Огляд», «Прогрес» і «Реліз» перечитують `/api/project` і перемальовують лише `#page` (`setPage`: той самий HTML не чіпає, відкриті `<details>` лишає), змінені числа підсвічуються (`.upd`). Нова вкладка показує дані з пам'яті й одразу перечитує. Додаєте файл, від якого залежать ці вкладки, — допишіть його в `data_version`, інакше вкладка його не помітить. «Редактор» і «Claude» опитування не перемальовує.
- **Сервер Studio** слухає лише 127.0.0.1. Кожен API-запит несе токен цього запуску (`__TOKEN__` у сторінці → `X-Token`). Дані кешуються через `cached(key, mtime(...), fn)` за часом зміни файлів. Процес завершується сам, коли вікно закрито (ping / `api/bye`). Друга копія на тому ж порту лише відкриває вікно першої.

- **Вікно** `studio/shell/StudioShell.cs` — WinForms + WebView2 з акрилом DWM (`DWMWA_SYSTEMBACKDROP_TYPE`). Показує ту саму сторінку; сторінка вмикає прозорі стилі (`html.acrylic`), коли бачить `window.chrome.webview`, і шле вікну прогрес рядком `"normal 0.42"` / `"paused 1"` / `"none 0"` (`taskbar()`). Хрестик вікна спершу питає сторінку (`"close?"`): вона відповідає `"close"` або, коли працює Claude чи є незбережена правка, показує власне вікно Studio (`m-close`, `closeRisks()`) і відповідає `"asking"`; мовчить 2 с — вікно закривається й так. Потім оболонка переходить на `about:blank`, щоб сторінка сказала серверу «bye» (без цього сервер жив би до таймауту).
- **Claude у Studio.** `claude_argv` збирає команду: `claude --settings <проєкт>/studio_hooks.json` і `--resume <id>` (у теці, де сесія почалася, — інакше Claude її не знайде) або стартовий запит. Перед стартом пише `studio_brief.md` (`brief()`). `tools/claude_hook.py` на події `SessionStart / UserPromptSubmit / Notification / Stop / SessionEnd` пише `claude_status.json`, а на `SessionStart` віддає бриф як `additionalContext`. `hook_state()` перекладає подію в стан (working / waiting / idle / ended) і уточнює ним `activity()`. Вбудований термінал — `conpty.Pty` (ConPTY через ctypes); вивід іде одним потоком `/api/term/stream` (сирі байти, `from=` — зсув для повторного підключення), введення — `/api/term/input` по черзі, щоб клавіші не обганяли одна одну. Сторінка тримає не більше одного потоку: їх обриває перехід на іншу вкладку чи проєкт.

- **Лендинг** `site/` — окреме репо `yigeye-site` зі своєю історією, під'єднане як git submodule (порожня тека → `git submodule update --init`). Зміни комітяться й пушаться спершу в `site`, потім тут — новий вказівник (`git add site`). Окремо від Studio: тексти, ігри й посилання у `site/build.py`, розмітка в `site/template.html`, стилі й скрипт у `site/public/site.css` і `site.js`, картинки в `site/public/img`. `site/public/index.html` руками не правити: його перезаписує `venv_uk\Scripts\python -I site\build.py` (заодно збирає `yigeye-site.zip`, який у git не йде).

## Пастки

- Скрипти запускаються як `python -I`, а він ігнорує `PYTHONIOENCODING`. Тому кожен скрипт сам робить `sys.stdout.reconfigure(encoding='utf-8')`.
- `.bat` і `.ps1` зберігаються з CRLF (`.gitattributes`). `setup.ps1` — UTF-8 **з BOM**: без нього Windows PowerShell 5.1 читає українські рядки як ANSI.
- Новий Python-пакет для скриптів — у `requirements.txt` з версією (його ставить `setup.bat` у `venv_uk`). Сама Studio лишається на стандартній бібліотеці.
- Studio знаходить Steam через реєстр (`steam_root`), а ігри — через `libraryfolders.vdf`, бо Steam може стояти на будь-якому диску.
- `StudioShell.cs` компілює `csc.exe` з .NET Framework 4 — це C# 5: без `$"..."`, `?.`, `nameof`, `=>`-членів. `build.ps1` передає `/codepage:65001`, інакше українські рядки в коді зіпсуються. WebView2 SDK — закріплена версія з SHA-256 у `build.ps1`.
- Номер сесії зі сторінки стає аргументом `claude`, тому `claude_argv` пропускає лише UUID (`SESSION_ID`) — інакше сторінка могла б передати будь-який прапорець.
- Висоту «Редактора» і «Claude» задає CSS (`main.fill`: `main` — flex-стовпчик, `.page` заповнює решту), а не JS. Термінал підганяє `ResizeObserver` на `.termin` — внутрішній блок без відступів, бо `FitAddon` міряє батька xterm разом із padding. Нових `innerHeight`-обчислень висоти не додавайте: вони й давали зайві смуги прокрутки.
- `` Ctrl+` `` (Claude ↔ попередня вкладка) ловить `keydown` документа; у терміналі `attachCustomKeyEventHandler` лише не пускає цю клавішу в Claude, перемикання робить той самий обробник документа.
- Розмір вікна за замовчуванням записано у двох місцях: `WINDOW` у `studio.py` (звідти — `--window-size` для Edge і `__WINDOW__` у сторінці) і `StudioShell.cs`. Edge, що вже працює у фоні, ігнорує `--window-size` для нового `--app`-вікна, тому сторінка один раз на вікно (`sessionStorage.sized`) робить `resizeTo` сама.
- Перевіряючи закриття вікна, шліть `WM_SYSCOMMAND SC_CLOSE` (як хрестик). `CloseMainWindow` / `WM_CLOSE` з іншого процесу WinForms вважає «Завершити завдання» (`CloseReason.TaskManagerClosing`), і вікно закривається без питання — так задумано.
- Друге вікно Studio з іншими `WEBVIEW2_*` змінними (наприклад `--remote-debugging-port`) не стартує, поки відкрите перше з тією ж текою даних WebView2, і падає в Edge. Для налагодження давайте йому свою теку: `WEBVIEW2_USER_DATA_FOLDER`.
- Хук запускається через `python.exe`, ніколи `pythonw.exe` (у нього немає stdout, і бриф не дійшов би до Claude) — `hook_python()`.
- `studio_brief.md`, `studio_hooks.json`, `claude_status.json` лежать у корені теки проєкту: `activity()` дивиться лише на робочі теки й файли конвеєра, тож запис цих файлів не вдає роботу Claude.

- Діалоги відкривати лише через `openM(id, елемент_для_фокуса)` і закривати `closeM`: вони роблять сторінку під діалогом `inert` і повертають фокус. Усе, що клікається, має бути кнопкою або містити її (`button.rowlink` без обробника: клік спливає до рядка) — `uitest.py` (`A11Y`) падає на елементах лише для миші, без назви і на тексті, дрібнішому за 11 px.
- Кольори в `index.html` — лише змінні з `:root`; hex поза ним не писати.

## Реліз інструментів

- Кожна зміна, яку користувачі отримають через `git pull`, — новий розділ угорі `CHANGELOG.md`: `## X.Y.Z — РРРР-ММ-ДД` і пункти людською мовою про те, що змінилося для користувача. Виправлення — +0.0.1, нова можливість — +0.1.0, +1.0.0 — лише за словом власника. Номер версії більше ніде не пишемо: Studio читає його з `CHANGELOG.md` і раз на 6 годин порівнює з `origin/HEAD`, щоб показати кнопку «Оновлення».
- Після пушу в main — тег: `git tag -a vX.Y.Z -m "X.Y.Z"; git push origin vX.Y.Z`.
