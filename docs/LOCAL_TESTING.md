# Локальна перевірка Shipmark

Окремий демосайт для ручної перевірки всіх функцій. Він має власну базу `db-local-demo.sqlite3` і ніколи не
чіпає `db.sqlite3`. Усе працює без GitHub, без справжньої пошти й без справжніх платежів.

## Автоматичні тести

Для повного набору встановіть у віртуальне середовище залежності з `requirements/dev.txt` і `requirements.txt`.
З кореня проєкту виконайте одну команду для послідовного прогону.

```bash
python manage.py test --settings=config.settings.dev --parallel 1
```

Тести пропускають `.env`, використовують тимчасову базу й файли, а іконки беруть із вихідної статики. Попередній
`collectstatic` не потрібен. Якщо в оболонці задано `DATABASE_URL`, Django використовує його для окремої тестової
бази. Для паралельного запуску замініть `--parallel 1` на `--parallel 4`.

`python scripts/check_static_links.py` перевіряє наявність локальних ресурсів із шаблонів і CSS. Для битого
посилання команда друкує шлях до джерела й номер рядка та завершується з помилкою.

## 1. Запуск (дві команди)

```bash
source .venv/bin/activate          # нове середовище: python3 -m venv .venv && pip install -r requirements/dev.txt
python manage.py setup_local_demo --settings=config.settings.demo
python manage.py runserver --settings=config.settings.demo
```

Перша команда робить міграції й друкує логіни та паролі трьох демоакаунтів. Повторний запуск нічого не дублює й
пише «Existing passwords still work». `--reset` видає нові паролі й відновлює приклади проєктів.

Що створюється:

| Що | Деталі |
|---|---|
| `demo-admin` | суперкористувач, адмінка за адресою `/demo-admin/` |
| `demo-builder` | «Open to work», Full stack, з Pro (видано вручну на 30 днів), контакт, закріплений проєкт |
| `demo-member` | «Available for freelance», Frontend, без Pro — на ньому перевіряти оформлення підписки |
| City Walks | усі три штампи (Repo owner, Domain verified, Steady), Featured, журнал за 12 тижнів (видно Ship Week), статистика за 12 тижнів |
| Recipe Box | лише Domain verified (для Steady ще мало перевірок) |
| Tea Timer (у demo-member) | лише Repo owner |
| Field Notes | чернетка (бачить лише власник) |
| Інше | новина, тема на форумі з відповіддю, тариф Pro за 9.99 / 99.90 USD для fake-провайдера |

Адреси прикладів закінчуються на `.invalid` — їх не можна відкрити, це навмисно. Щоб перевірити справжній домен і
репозиторій, створіть свій тестовий проєкт з адресами, якими володієте.

## 2. Як увійти під різними людьми

Відкрийте `http://localhost:8000/_dev/login/` і введіть логін і пароль з термінала. Ця сторінка існує лише з
`--settings=config.settings.demo` (DEBUG + SQLite) і пускає лише демоакаунти. Щоб порівняти двох людей одночасно,
друге вікно відкрийте в приватному режимі. Адмінка: `http://localhost:8000/demo-admin/` під `demo-admin`.

## 3. Як вмикати й вимикати Pro і Спільноту

Скопіюйте `.env.local.example` у `.env.local` і змініть значення, потім перезапустіть сервер:
`COMMUNITY_ENABLED`, `BILLING_ENABLED`, `EMAIL_NOTIFICATIONS_ENABLED` — `true` або `false`. Змінні оболонки мають
пріоритет над файлом. Community додатково має перемикач в адмінці: **Site → Site settings** (On / Off / Follow the
environment). Залиште **Follow the environment**, щоб керувати спільнотою змінною `COMMUNITY_ENABLED`.
Без значень у середовищі чи .env обидві функції вимкнені. `true`, `1` і `yes` їх вмикають незалежно від регістру
та зовнішніх пробілів. Файл-приклад демосайту явно вмикає обидві функції для локальної перевірки.

На Heroku використайте **Dashboard → Settings → Reveal Config Vars** або
`heroku config:set BILLING_ENABLED=true -a <app>` чи `heroku config:set COMMUNITY_ENABLED=true -a <app>`.
Зміна на `false` вимикає функцію. Heroku перезапускає dyno автоматично.

## 4. Підписка Pro через fake

За замовчуванням оплата закрита: кнопки Buy / Get Pro ведуть на «Subscriptions are coming soon». Щоб перевірити
тестову оплату, додайте в `.env.local` рядок `BILLING_CHECKOUT_OPEN=true` і перезапустіть сервер.

Під `demo-member`: футер → **Pricing** → місяць (9.99) або рік (99.90) → **Get Pro** → уявна сторінка оплати →
**Pay** → сторінка «Thank you». Далі **Settings → Billing**: стан, «портал» (скасувати, поновити, невдалий платіж,
завершити, повернути кошти), скасування наприкінці періоду. В адмінці: **Billing → Plans / Subscriptions** (ручна
видача й відкликання Pro) і журнал подій. Інші ціни для fake: `python manage.py seed_fake_billing --month 4.99
--year 49.90 --settings=config.settings.demo` (діє, лише поки тарифу ще немає; наявний змінюйте в адмінці).

## 5. Як подивитися листи

Пошта демо — `console`: листи не відправляються, а друкуються в терміналі. Увімкніть категорії в **Settings →
Notifications**, зробіть дію (підписка, Pro, зміна адреси) і запустіть у другому терміналі:

```bash
python manage.py send_email_queue --settings=config.settings.demo     # надсилає чергу (друкує листи)
python manage.py send_weekly_digest --force --settings=config.settings.demo
```

Посилання підтвердження адреси й відписки беріть з надрукованого листа. Готові HTML-версії всіх листів зі
скриншотами: `python scripts/email_previews.py` → `.upgrade-screens/emails/`.

## 6. З телефона в тій самій Wi-Fi мережі

1. Адреса комп'ютера: `hostname -I` (наприклад `192.168.1.20`).
2. У `.env.local`: `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.20`, `SITE_URL=http://192.168.1.20:8000`,
   `CSRF_TRUSTED_ORIGINS=http://192.168.1.20:8000`.
3. `python manage.py runserver 0.0.0.0:8000 --settings=config.settings.demo` і відкрийте адресу на телефоні.
4. Якщо увімкнено UFW: `sudo ufw allow from 192.168.1.0/24 to any port 8000 proto tcp`; після перевірки —
   `sudo ufw delete allow from 192.168.1.0/24 to any port 8000 proto tcp`.

Без телефона: інструменти розробника браузера → режим пристрою, ширини 360, 390, 768 і 1440 px, обидві теми.
Сервер зупиняється клавішами Ctrl+C.

## 7. Чекліст «що перевірити»

- [ ] Гість: головна, Discover (Projects і People, фільтри, сортування), `/builders/`, пошук людей, новини, How proof works, юридичні сторінки, 404.
- [ ] Мови: перемикач у футері (8 мов, зокрема русский); браузер лише з `ru` показує англійську, явний вибір — російську.
- [ ] `demo-builder`: профіль (штампи з датами, Proof wall, Ship Week, закріплення, Contact), City Walks (Visit live, журнал, бейдж для README), статистика `/settings/insights/`, портфоліо для друку, SVG-бейджі.
- [ ] Налаштування: кожен розділ зберігається; аватар і обкладинка; посилання; мова; експорт даних (JSON).
- [ ] Проєкт: створити чернетку, додати скриншоти (до 4), змінити порядок, опублікувати, запис у журнал, зняти з публікації; у приватному вікні — чужа чернетка дає 404.
- [ ] `demo-member`: лайк і підписка на demo-builder, скарга на проєкт, оформлення й скасування Pro.
- [ ] Community: тема, відповідь, голос, редагування й видалення свого; режими On/Off/Follow в адмінці.
- [ ] Підтримка: форма з вкладенням → повідомлення в адмінці **Support**.
- [ ] Модерація: `/mod/` під `demo-admin`, рішення по скарзі, санкція, AuditLog.
- [ ] Пошта: черга, дайджест, відписка з листа, підтвердження нової адреси.
- [ ] Обидві теми (перемикач у футері) і ширина 360 px — без горизонтального скролу й обрізаних кнопок.
- [ ] Видалення акаунта — лише на окремому тестовому акаунті (наприклад, створеному в адмінці **Test data**).
