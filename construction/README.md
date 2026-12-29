# Anbar — tikinti layihələri
Tikinti materiallarının mərkəzi anbar və ayrı-ayrı layihələr üzrə idarə edilməsi.
Mövcud Lacinsatis çörək satış tətbiqindən tam ayrıdır: fərqli baza, giriş və proseslər.
Bu ilk işlək versiya daxili sınaq üçündür.

## İşə salmaq
Python 3.12 (və ya Docker Compose) tələb olunur. `construction/` qovluğunda:
1. `pip install -r requirements.txt`
2. `export WAREHOUSE_ADMIN_USERNAME=admin`
3. `export WAREHOUSE_ADMIN_PASSWORD='YOUR_UNIQUE_STRONG_PASSWORD'` — minimum 12 simvol.
4. `python server.py` — http://127.0.0.1:8080

İlk açılışda administrator yaradılır. Sonradan yeni istifadəçilər panelin
İstifadəçilər bölməsindən yaradılır. Parollar PBKDF2 ilə heşlənir; verilənlər
SQLite bazasında saxlanır. İlk admin parolunu dəyişmək yalnız env dəyişməklə mümkün deyil.

Docker: `cp .env.example .env`, .env-də parolu təyin edin, `docker compose up -d --build`.
Server yalnız 127.0.0.1:8080 üzərindən açılır. İstehsalat istifadəsindən əvvəl
HTTPS reverse proxy (orijinal Host header-i qorunmalıdır), WAREHOUSE_SECURE_COOKIE=1,
müntəzəm SQLite backup (SQLite backup API), giriş idarəetməsi və təhlükəsizlik
yoxlaması konfiqurasiya edilməlidir. Docker volume məlumatı saxlayır.

## Əməliyyat axını
- Kataloq: material kodu, adı, kateqoriyası, ölçü vahidi, minimum qalıq.
- Excel və CSV idxalı: ilk sətir `code,name,category,unit,minimum`. Materiallar
  ilkin olaraq sıfır qalıqla yaradılır; alışlar mədaxil kimi ayrıca yazılır.
  Mövcud və təkrar kodlar idxalı dayandırır, heç bir sətir qismən yazılmır.
- Təchizatçı → mərkəzi anbar (mədaxil).
- Layihə üzrə tələbnamə → təsdiq → faktiki təhvil → layihə anbarı.
- Çatışmayan materiallar rəngli göstərilir; hissə-hissə göndərmək mümkündür.
- Layihədən layihəyə və ya mərkəzi anbara transfer; layihədə istifadə.
- Anbar qalığından çox çıxış və tələb olunan miqdardan artıq göndəriş bloklanır.
- Hər hərəkətdə vaxt, məsul şəxs, mənbə, təyinat, miqdar və sənəd qeydi saxlanır.
- CSV hesabatları, layihə üzrə məhdud istifadəçi çıxışı.

## Rollar
- Administrator: bütün əməliyyatlar, layihələr və istifadəçilər.
- Layihə rəhbəri: yalnız təyin olunan layihə, tələbnamə yaratmaq/təsdiqləmək/rədd etmək, istifadə.
- Sahə mühəndisi: yalnız təyin olunan layihə, tələbnamə və material istifadəsi.
- Anbar müdiri: kataloq, idxal, mədaxil, çıxış, transfer, istifadə.
- Anbar işçisi: mədaxil, çıxış, transfer, istifadə.
- Təchizat üzrə məsul və rəhbər: qalıqları, tələbnamələri, hesabatları oxumaq.

Miqdar vahidləri qarışdırılmır: yekunda material çeşidi sayı göstərilir.
Qalıqlar millivahid səviyyəsində tam ədədlərlə saxlanır. Tələbnamə təsdiqi
rezerv etmir; faktiki göndərişdə atomik transaction ilə qalıq yenidən yoxlanılır.

## Test
`python -m unittest discover -s tests -v`

## Növbəti mərhələ
Transferin qarşı tərəfdən ayrıca elektron qəbul təsdiqi, sənəd əlavələri,
material şəkilləri, daha dərin təchizat/satınalma prosesi, istifadəçi redaktəsi
və parol yeniləmə prosesi, qiymət/maliyyə modulu (tələb olunarsa), Excel
hesabatlarının birbaşa XLSX ixracı və yerləşdirmə zamanı təhlükəsizlik auditi.
