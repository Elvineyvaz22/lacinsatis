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
- Sahə mühəndisi → birbaşa anbar müdirinə tələbnamə → faktiki təhvil → layihə anbarı.
  Rəhbər təsdiqi tələb olunmur. Köhnə gözləyən tələbnamələr işə salınarkən göndəriş üçün açılır,
  baxılmış və bağlanmış köhnə tələbnamələr saxlanılır.
- Çatışmayan materiallar rəngli göstərilir; hissə-hissə göndərmək mümkündür.
- Təchizat: bütün açıq tələbnamələrin material ehtiyacı mərkəzi qalıqla müqayisə edilir.
  Təchizat məsulu sifariş yaradır; yolda olan sifarişlər ayrıca hesablanır.
  Anbar müdiri faktiki gələn miqdarı qismən və ya tam mədaxil edir.
- Layihədən layihəyə və ya mərkəzi anbara transfer; layihədə istifadə.
- Anbar qalığından çox çıxış və tələb olunan miqdardan artıq göndəriş bloklanır.
- Hər hərəkətdə vaxt, məsul şəxs, mənbə, təyinat, miqdar və sənəd qeydi saxlanır.
- CSV hesabatları, layihə üzrə məhdud istifadəçi çıxışı.

## Rollar
- Texniki Super Admin: bütün əməliyyatlar, layihələr və istifadəçilər.
- Rəhbər: bütün layihələrə, qalıqlara, tələbnamələrə, təchizata və hesabatlara baxış.
- Sahə mühəndisi: yalnız təyin olunan layihə, birbaşa tələbnamə və material istifadəsi.
- Anbar müdiri: kataloq, idxal, mədaxil, çıxış, transfer, istifadə.
- Təchizat üzrə məsul şəxs: çatışmazlıqları izləmək, satınalma sifarişləri yaratmaq/ləğv etmək;
  materialın faktiki mədaxilini anbar müdiri qeyd edir.

Əvvəlki Layihə rəhbəri və Anbar işçisi rolları yeni istifadəçilərə təyin edilmir,
amma mövcud hesablar girişi itirməsin deyə əvvəlki məhdud girişləri saxlanılır.

Miqdar vahidləri qarışdırılmır: yekunda material çeşidi sayı göstərilir.
Qalıqlar millivahid səviyyəsində tam ədədlərlə saxlanır. Tələbnamə yaradılması
rezerv etmir; faktiki göndərişdə atomik transaction ilə qalıq yenidən yoxlanılır.

## Test
`python -m unittest discover -s tests -v`

## Növbəti mərhələ
Transferin qarşı tərəfdən ayrıca elektron qəbul təsdiqi, sənəd əlavələri,
istifadəçi redaktəsi
və parol yeniləmə prosesi, qiymət/maliyyə modulu (tələb olunarsa), Excel
hesabatlarının birbaşa XLSX ixracı və yerləşdirmə zamanı təhlükəsizlik auditi.
Material şəkilləri nəzərdə tutulmur.
