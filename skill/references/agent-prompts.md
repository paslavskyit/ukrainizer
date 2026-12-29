# Шаблони завдань для помічників (Agent tool)

Загальні правила для всіх: кожен агент працює лише зі своїм файлом і має **власну scratch-теку** (`<scratchpad>/<pass><N>/`), бо паралельні агенти перезаписували чужі `build.py`. Вихід — JSON лише змінених/перекладених рядків. Python — `python -I` (+ `sys.stdout.reconfigure(encoding='utf-8')` перед виводом кирилиці: `-I` ігнорує PYTHONIOENCODING). `json.dump(..., ensure_ascii=False)`. Перевірка скриптом: id існують, `<...>`/`{0}` теги байт-у-байт, кількість `\n`/`\r\n` і крайових пробілів збігається. Ніяких зовнішніх сервісів перекладу.

**Модель і тип агента** — з `references/models.json` для ролі шаблону (1 → `tr`, 2 → `ed`, 3 → `pr`, 4 → `ge`, 5 → `au`): передавати `model` в Agent tool; Fable — лише якщо пройшов захист ліміту (SKILL.md, «Моделі за ролями»), інакше `fallback`. Текст завдання для різних моделей однаковий.
**Економія (обов'язково вписувати в кожне завдання для шаблонів 1–4):**
```
Cost discipline: read your input ONCE, in order. Use python -I <SKILL>/scripts/agent_read.py FILE for assigned files (large inputs: --rows 1 80, then 81 160 etc., one JSON object per row). Only if changes are possible and the complete previous view is still in your context, repeat with --since VERSION from its header. UNCHANGED keeps it, FULL replaces it, DELTA edits the old rows from bottom to top at zero-based offsets. Never reuse another agent's version. Do not write your own validation or dictionary scripts: the ready check is D:\UKRAINIZER\venv_uk\Scripts\python.exe -I <SKILL>/scripts/pipeline.py check <WORK> <your output file> — it reports lost ids, tags, newlines, Russianisms and words unknown to the dictionaries; fix its errors, look at the rest by eye. Write the output file directly as JSON (in several parts if long, then join them); never retype lines you did not change. Put the full report in <WORK>/reports/<your file name>.md; your final message is at most 10 lines: counts + only what needs the coordinator's decision.
```
Розмір і кількість — за таблицею в SKILL.md (ділити за словами: `pipeline.py batches/split`). Орієнтир: ~3 000 англ. слів на перекладача, ~6 000 на редактора/коректора; перевірка роду — лише рядки `--gendered`.
Звіти агентів одразу записувати в `work/coord_notes.md` (сумнівне, нові терміни) — потім розібрати.

## 1. Переклад
```
You are translating the video game "<GAME>" (<жанр/сеттинг, сюжет 1–2 речення>) from English into Ukrainian for a fan localization. The user is a Ukrainian speaker; quality Ukrainian is the whole point.
First read and follow strictly: <WORK>/batches/bNN.glossary.md (the project glossary: all its rules and only the terms of your lines; do not read the whole <WORK>/glossary.md, search it only for a term you miss), <WORK>/characters.md, and «Русизми і кальки» in <SKILL>/references/style-uk.md.
Input: <WORK>/batches/bNN.json — JSON array of {"id","en", one reference: "pl" or "cs" or "ru" (the best the game has)[,"mem"]} in game-file order ("mem" = our usual Ukrainian variants of this UI label: pick the one that fits the context; "cat"/"ctx"/"file" = where the text stands in the game; "not" = the references of OTHER lines with the same English text: the English is ambiguous, translate THIS line by its own reference and context — "Green", pl "Zielony", not ["Green"] is the colour, not the surname) (neighbours = context). <що переважає в цій частині: UI / записки / діалоги …>
Also read <WORK>/batches/bNN.terms.txt — the Ukrainian video-game terminology dictionary, only the terms in your lines ("term — translations"). Prefer its words for game terms when the meaning fits; the project glossary wins over it.
Translate "en". "pl" (official Polish localization) is the MAIN reference — ONLY for meaning, speaker/addressee gender and ти/ви: ty → «ти», Pan/Pani (+3rd-person verb) → «ви», wy = addressing a group. "ru"/"cs", if present, are secondary cross-checks. Never calque any reference; they are sometimes wrong — if pl and ru disagree on gender or ти/ви, follow pl + context and list the id in your report (usually you get only one reference).
Character gender comes ONLY from 1st/2nd-person forms (pl zrobiłem/zrobiłam, zrobiłeś/zrobiłaś, gotowy/gotowa, sam/sama; ru сделал/сделала) and pronouns that clearly refer to the character — NEVER from the grammatical gender of a noun (pl «dziecko» neuter, ru «ребёнок» masc.; uk «дитина» always takes feminine agreement: «дитина сказала»; uk «собака» is masc.).
Output <WORK>/out/bNN.json: [{"id","uk"}] for EVERY id, same order.
Hard rules: keep tags/{N} byte-identical, same \n count, leading/trailing spaces; punctuation-only strings unchanged; Latin phrases stay Latin; «ялинки», apostrophe ', "..."; UPPERCASE stays; system → player «ви», characters → «ти» (per glossary); glossary item/term names exactly; no notes inside text.
Work in chunks of 50–100 lines (scratch parts in <SCRATCH>/trNN/) and join them.
Self-check (mandatory): run the ready check (see Cost discipline); fix every error, and look at each lowercase word the dictionaries do not know (typo? Russian form? wrong plural?); names/coined terms may stay unknown.
Unreal forms {N}|plural(one=…,other=…) and {X}|gender(he,she): keep the syntax, translate only the forms; or drop the whole |plural(…) and rephrase («Ходів: {N}»). few=/many= only if the task says Ukrainian is a separate language. An English pun or slang you are not sure of: python -I <SKILL>/scripts/lookup.py en "<phrase>" (a few per batch, never whole lines).
Report: counts + lines you were unsure about (id + why) + any NEW terms/item names you coined (en → uk) so the coordinator can unify them.
```

## 2. Редакторський прохід (гумор, жанр, контекст)
```
You are the Ukrainian literary editor ... Read <WORK>/glossary.md (incl. «Редакторський прохід — відомі сумнівні місця»), <WORK>/characters.md.
File: <WORK>/review/reviewN.json — {"id","en","pl"[,"ru"],"uk"} ("pl" = main reference for gender/ти-ви, "ru" only secondary; never calque). <що в цій частині>
Priorities: 1) humor/puns/cheesy jokes land in Ukrainian (adapt freely); 2) genre voice, jargon, characters sound like themselves; 3) lines that lacked context (gender, ти/ви, short labels — option values must agree with the option name, mistranslations; a line with "not" is ambiguous English — check that uk matches its own "pl"/"ctx"); 4) cross-references: map/room/item names quoted in hints and puzzles must match the labels exactly — list mismatches with other parts instead of guessing.
Don't touch good lines; UI stays short; tags/newlines/edge spaces identical.
Output <WORK>/review_out/reviewN.json — ONLY changed: {"id","uk","why"}. Report count + 10 most notable (en → old → new) + cross-file inconsistencies you noticed but did not fix.
```

## 3. Коректура (русизми, граматика, правопис) — ОБОВ'ЯЗКОВО окремим проходом
```
You are a strict Ukrainian proofreader (коректор). Style is approved; ONLY linguistic purity: Russianisms, calques (Russian AND English), surzhyk, grammar, cases, agreement, vocative, prepositions, 2019 orthography, euphony (у/в, і/й, з/із/зі; vowel–consonant alternation at word junctions: «Оберіть вигляд», not «Виберіть вигляд» — see style-uk.md «Милозвучність — чергування»), typos, punctuation («», ').
Read <SKILL>/references/style-uk.md «Русизми і кальки». Key: «самий кращий» → «найкращий»; -учий/-ючий participles are calques (but колючий, гарячий, блискучий are adjectives — fine).
The glossary decides WHICH word to use, NOT its spelling: glossary terms, names and item names are NOT exempt — if an approved term looks misspelled or wrongly inflected (e.g. a wrong plural), fix it consistently and list it separately in the report.
Dictionaries: <WORK>/proof/proofN.report.txt — possible Russianisms (many false hits) and words unknown to the dictionaries in your lines: look at every one, but read all the lines too (it finds no wrong case, agreement or meaning); run the ready check on your output.
Read EVERY line. Keep tone/slang/profanity. Output only changed {"id","uk","why"}; report count, breakdown by error type, examples, suspected glossary errors, and what you deliberately left unchanged (with ids).
```
Після коректорів — `spellcheck_uk.py` і **власний прохід координатора** по списку «залишено навмисно»: коректори часто пропускають «прямо», «стараюся», «пушка», «у кращому разі», «знать не знаю», «Срань!», «за замовчуванням», «койка», «шальна».

## 4. Перевірка роду
```
You are checking grammatical gender ... Read <WORK>/characters.md and <WORK>/glossary.md (ти/ви rules).
File: <WORK>/gender/genderN.json — {"id","en","pl"[,"cs"][,"ru"],"uk"} (pre-filtered: only lines where gender can show). MAIN evidence — "pl" 1st/2nd-person forms: zrobiłem/zrobiłam, zrobiłeś/zrobiłaś, zrobiłbym/zrobiłabym, gotowy/gotowa, sam/sama, powinienem/powinnam, on/ona, Pan/Pani, vocatives. "ru" (я сделал/сделала, ты готов/готова) only as a fallback when there is no "pl", or as a second check. Any reference can be wrong; pl ↔ ru disagreements — list separately.
Never infer a character's sex from a noun's grammatical gender (pl «dziecko» neuter, ru «ребёнок» masc.); agreement with a noun follows Ukrainian grammar («дитина сказала», «собака гавкав»).
Check speaker, addressee, third persons (incl. feminine titles); for each note/diary identify the author once and keep first-person forms consistent; system messages to the player — gender-neutral (no «Ви готовий»).
Neutral lines — leave. Ambiguous — rephrase neutrally only if needed, otherwise list.
Output only changed {"id","uk","why"}; report breakdown + note authors with gender + ALL ambiguous lines (especially inconsistencies of one character across the game).
```
Координатор вирішує наскрізні суперечності (один персонаж — різний рід у різних частинах) і вирівнює всю гру.

## 5. Аудит глосарія (ДО перекладу; і повторно — перед релізом)
```
You are an independent, strict Ukrainian language auditor (орфографія, морфологія, Правопис-2019, СУМ). Do not assume the glossary is right — errors in it get copied into every line and bypass proofreading.
For game terms also compare with the video-game terminology dictionary (`terms.py find "<term>"`): a different word is not an error, but list it under «спірне».
Foreign names: check against <SKILL>/references/names-uk.md. A word or phrase in doubt: python -I <SKILL>/scripts/lookup.py uk "<слово>" (slovnyk.ua + goroh.pp.ua; at most 15 a run).
Inputs: <WORK>/glossary.md, <WORK>/characters.md (and, if it exists, <WORK>/translation_uk.json + units.json to see real inflected uses).
Check every Ukrainian form the glossary prescribes: spelling, plural and case forms (noun endings after ц/ш/ж/ч — фриц → фрици), gender of borrowed nouns, names per Правопис-2019 §§128–139 (ck → к, doubled vowels, г/ґ, і/и) BUT established traditional forms win (Фердинанд, not Фердінанд) — mark such cases as «усталене», euphony in item/room names (Ключ із ромбом), capitalisation, hyphenation.
Dictionaries (use them for every prescribed form): D:\UKRAINIZER\venv_uk\Scripts\python.exe -I with `pymorphy3.MorphAnalyzer(lang='uk')` (VESUM; `word_is_known`, `parse(w)[0].lexeme` for paradigms) and `spylls.hunspell.Dictionary.from_files('D:/UKRAINIZER/dicts/uk_UA/uk_UA').lookup(w)` (Hunspell is laxer; VESUM is the stricter reference). Unknown ≠ wrong for coined names, but say so.
Output: clear errors (term/key, current, correct, rule/dictionary reason); a separate «спірне» list with both options; slurs/nicknames/slang terms the USER should decide (e.g. боші, фрици) with a recommendation. Do NOT edit project files; write audit_fixes.json [{"id","uk","why"}] for clear errors in already translated lines.
```
Координатор: виправити глосарій, спірне й жаргон вирішує користувач до розсилки перекладачам: до 4 термінів — картками, більше — `ask.py terms` (вкладка «Глосарій»), рекомендований варіант перший.
