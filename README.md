# 📥 מערכת לקליטת מסמכים: Orchestrator + Skills

[![tests](https://github.com/leahlevovitz/document-intake-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/leahlevovitz/document-intake-agent/actions/workflows/tests.yml)

מערכת שמקבלת תיקייה של מסמכים מעורבבים (חשבוניות, קבלות, דפי בנק, סריקות וצילומים), מזהה כל מסמך,
מחלצת ממנו את הנתונים עם Claude, **בודקת שהמספרים מסתדרים**, ומפיקה קובץ אקסל מסודר להנהלת חשבונות,
עם גיליון נפרד של כל מה שצריך עין אנושית.

## מה זה עושה

```
inbox/ (PDF, תמונות, טקסט)
   │
   ▼
┌──────────────────────── Orchestrator ────────────────────────┐
│ 1. קריאה      PDF → טקסט  |  סריקה / תמונה → Claude Vision   │
│ 2. זיהוי סוג   חוקים קודם, Claude רק כשהחוקים לא בטוחים        │
│ 3. ניתוב       ─────────────┬───────────────┬────────────────  │
│                             ▼               ▼               ▼  │
│                      extract-invoice  extract-receipt  extract-bank-statement   ← Skills
│ 4. בדיקות      מע"מ, סכומים, ח.פ, תאריכים, יתרות, כפילויות     │
└───────────────────────────────────────────────────────────────┘
   │
   ▼
output/intake_*.xlsx   סיכום | חשבוניות | קבלות | תנועות בנק | לבדיקה
output/run_report.json
```

### דוגמה מהרצה על תיקיית הדוגמאות

| קובץ | זוהה כ- | סטטוס | למה |
|---|---|---|---|
| `invoice_office_supplies.txt` | חשבונית | ✅ תקין | |
| `invoice_it_support.pdf` | חשבונית | ✅ תקין | PDF עם עברית הפוכה, תוקן אוטומטית |
| `receipt_client_payment.txt` | קבלה | ✅ תקין | זוהה כקבלה למרות שמוזכרת בה חשבונית |
| `bank_statement_november.txt` | דף חשבון | ✅ תקין | 5 תנועות, כל היתרות מתאימות |
| `invoice_wrong_vat.txt` | חשבונית | ⚠️ לבדיקה | מע"מ 425 במקום 450 (18% מ-2,500) |
| `invoice_office_supplies_copy.txt` | חשבונית | ⚠️ לבדיקה | כפילות: אותה חשבונית כבר נקלטה |
| `receipt_scan.png` | קבלה | ✅ עם Claude / ⚠️ בלי | צילום: נקרא עם Claude Vision |
| `meeting_notes.txt` | לא מזוהה | ⚠️ לבדיקה | לא מסמך הנהלת חשבונות |

## הרצה

```bash
pip install -r requirements.txt
copy .env.example .env          # ולהכניס ANTHROPIC_API_KEY

python -m intake run samples/inbox --out output
```

בלי מפתח API המערכת עדיין עובדת: היא מחלצת עם חוקים, ורק סריקות ותמונות מסומנות לבדיקה.

```bash
python -m intake run samples/inbox --no-llm        # בלי Claude בכלל
python -m intake extract samples/inbox/invoice_wrong_vat.txt   # מסמך אחד, פלט JSON
python -m pytest -q                                # 33 בדיקות, בלי מפתח ובלי אינטרנט
```

### עם Claude Code

הפרויקט כולל Skills של Claude Code בתיקייה `.claude/skills/`. פותחים את התיקייה ב-Claude Code וכותבים
"תקלוט את המסמכים בתיקיית inbox". ה-Skill `process-documents` הוא ה-Orchestrator: הוא מריץ את הצינור,
קורא את הדוח, ומפעיל את ה-Skill המתאים לכל מסמך שנתקע.

| Skill | תפקיד |
|---|---|
| `process-documents` | Orchestrator: מריץ, קורא את הדוח, מנתב מסמכים בעייתיים, מסכם לרואה החשבון |
| `classify-document` | מכריע מה סוג המסמך כשהזיהוי האוטומטי לא בטוח |
| `extract-invoice` / `extract-receipt` / `extract-bank-statement` | חילוץ ובדיקה לכל סוג |
| `review-issues` | מתרגם כל ממצא בדיקה להנחיה ברורה לרואה החשבון |

## החלטות תכנון

- **חוקים קודם, מודל כשצריך.** זיהוי הסוג מתחיל במילות מפתח (מהיר וחינמי), ו-Claude נקרא רק כשהחוקים לא בטוחים.
- **פלט מובנה בלבד.** החילוץ עם Claude נעשה עם Tool Use כפוי וסכמת JSON לכל סוג מסמך, כך שאין טקסט חופשי לפענח.
- **לא מנחשים מספרים.** ערך שלא מודפס במסמך נשאר ריק. המודל מתבקש להעתיק, לא לחשב.
- **בדיקות הן הליבה.** מע"מ מול סכום לפני מע"מ, סכום כולל, ספרת ביקורת של ח.פ / ע.מ, יתרה רצה בדף בנק,
  תאריך עתידי וכפילויות בין קבצים. ממצא הוא תוצאה לרואה החשבון, לא באג לתקן.
- **גיבוי בכל שלב.** אם Claude לא זמין או מחזיר תשובה לא תקינה, ה-Skill עובר לחוקים ומסמן אזהרה.
  קובץ אחד שקורס לא עוצר את ההרצה.
- **חיסכון בעלויות.** ההוראות הקבועות נשמרות ב-Prompt Cache, ומסמך ארוך נחתך לפני שהוא נשלח.

## מבנה

```
intake/
  orchestrator.py      ניהול הצינור, כפילויות, דוח
  classifier.py        זיהוי סוג מסמך
  reader.py            PDF / טקסט / תמונות (Claude Vision)
  llm.py               חיבור ל-Claude: חילוץ מובנה ותמלול סריקות
  skills/              Skill לכל סוג מסמך: סכמה, חוקים, נרמול, בדיקות
  exporter.py          אקסל מימין לשמאל
.claude/skills/        Skills של Claude Code
tests/                 33 בדיקות, כולל הנתיב של Claude עם לקוח מדומה
samples/inbox/         מסמכים לדוגמה, כולל מקרים שגויים בכוונה
```

## הוספת סוג מסמך (למשל תלוש שכר)

1. מחלקה חדשה ב-`intake/skills/` שיורשת מ-`Skill` (סכמה, חוקים, `normalize`, `validate`).
2. רישום ב-`intake/skills/__init__.py` ומילות מפתח ב-`classifier.py`.
3. גיליון ב-`exporter.py`, Skill ב-`.claude/skills/`, ובדיקות.

---
👩‍💻 Leah Levovitz · [GitHub](https://github.com/leahlevovitz) · [Portfolio](https://leahlevovitz.github.io)
