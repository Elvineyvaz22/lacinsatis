# Anbar — tikinti layihələri
Tikinti materiallarının hər layihə üzrə ayrı qalıqla idarə edilməsi; yeni sistemdə mərkəzi anbar yoxdur.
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
- Əvvəl layihə yaradılır. Materialın əl ilə əlavə edilməsi, mövcud materialın
  başqa layihəyə əlavə edilməsi, Excel/CSV idxalı və mədaxil üçün layihə seçilməlidir.
- Kataloq kodu ümumi identifikatordur; eyni kod müxtəlif layihələrdə fərqli qalıqla
  istifadə oluna bilər. Mövcud kodun adı və ölçü vahidi dəyişdirilmədən təkrar
  istifadə olunur. Material kateqoriyası və minimum həddi kataloqda ümumidir.
- Excel və CSV idxalı: ilk sətir `code,name,category,unit,minimum,stock`.
  Alternativ başlıqlar: Kod, Material adı, Kateqoriya, Ölçü vahidi, Minimum qalıq, İlkin qalıq.
  Sonuncu (stock) seçimlidir; boş olduqda ilkin qalıq 0-dır. Göstərilən ilkin
  qalıq seçilmiş layihəyə mədaxil kimi yazılır. Eyni layihədə təkrar kodlar
  idxalı dayandırır, heç bir sətir qismən yazılmır.
- Anbar müdiri layihə üzrə tələbnamə yaradır. Hər sətir həmin layihənin faktiki
  qalığı ilə yoxlanır; açıq tələbnamələr üzrə stok əvvəl yaranan tələbnamədən
  başlayaraq bölünür, eyni stok iki açıq tələbə hesablanmır.
- Təchizatçı hər layihə üzrə avtomatik çatışmazlığı görür. Həmin layihəyə
  yolda olan transfer və açıq satınalma sifarişləri yeni alınmalı miqdarı azaldır,
  amma faktiki qalıq yalnız qəbul zamanı artır.
- Satınalma sifarişi bir layihəyə bağlıdır; anbar müdiri faktiki gələn materialı
  həmin layihəyə mədaxil edir. Başqa layihədə olan stok avtomatik sayılmır.
- Layihələrarası transfer: mənbə qalığı göndəriş zamanı azalır, təyinat qalığı
  yalnız faktiki qəbulda artır. Tam/qismən qəbul, fərq qeydi və yolda qalıq saxlanılır.
- Tələbnaməni bütün materiallar kifayət etdikdə tamamlamaq olar. Bu, materialın
  hazır olmasının təsdiqidir; faktiki sərfiyyat ayrıca “İstifadə” əməliyyatı ilə
  qeyd edilir. Tamamlanmış tələbnamə yeni çatışmazlığa daxil deyil.
- Hər hərəkətdə vaxt, məsul şəxs, mənbə, təyinat, miqdar və sənəd qeydi saxlanır.
- Material, layihə qalıqları və hərəkətləri üzrə CSV hesabatları.

## Rollar
Yeni hesablar üçün yalnız üç rol mövcuddur:
- Super Admin: bütün əməliyyatlar, layihələr, istifadəçilər və rol dəyişiklikləri.
- Anbar müdiri: material kataloqu və idxal, layihə yaratma, hər layihə üzrə
  tələbnamə, mədaxil, tamamlanma, transfer, sahədə faktiki qəbul və fərq qeydi,
  layihədə material istifadəsi, anbar və hesabatlar. İstifadəçi idarə etmir.
- Təchizatçı: çatışmazlıqları izləmək, satınalma sifarişləri yaratmaq/ləğv etmək;
  materialın faktiki mədaxilini anbar müdiri qeyd edir.

Köhnə rollardakı mövcud hesabların əvvəlki məhdud səlahiyyətləri avtomatik
genişləndirilmir. Super Admin İstifadəçilər bölməsində həmin hesabı üç yeni
roldan birinə keçirə bilər; rol dəyişikliyi əvvəlki sessiyaları ləğv edir.

Miqdar vahidləri qarışdırılmır: yekunda material çeşidi sayı göstərilir.
Qalıqlar millivahid səviyyəsində tam ədədlərlə saxlanır. Mənfi qalıq və artıq
qəbul atomik tranzaksiya ilə bloklanır.

## Köhnə bazadan keçid
- Yeni bazalarda mərkəzi anbar yaradılmır. Köhnə mərkəzi stokun müsbət qalığı
  varsa, yalnız “Köhnə qalıq (bölüşdürülməmiş)” kimi görünür; layihəyə transfer
  oluna bilər. Yeni alış və ya transfer ona mədaxil edilmir.
- Əvvəlki stok, istifadəçilər, göndərişlər və tarixçə olduğu kimi saxlanır.
  Heç bir köhnə qalıq layihəyə avtomatik bölüşdürülmür.
- Göndərilməmiş açıq köhnə tələbnamələr layihə əsaslı tələbnaməyə çevrilir.
  Əvvəldən göndərilmiş hissəsi olan açıq tələbnamənin qalan tələbi “Qalan ehtiyacı
  keçir” ilə yeni tələbnaməyə köçürülür; köhnə faktiki qəbullar davam edə bilər.
- Köhnə layihəsiz satınalmada ilk yeni qəbul zamanı layihə seçilməlidir.
  Əvvəl qəbul edilmiş miqdarın tarixi stok qeydləri dəyişdirilmir.

## Test
`python -m unittest discover -s tests -v`

`node tests/test_ui.cjs` — interfeys şablonlarının rol və qəbul miqdarı testi.

## Növbəti mərhələ
Göndəriş fərqinin araşdırılması/yekun bağlanması, sənəd əlavələri,
istifadəçi redaktəsi
və parol yeniləmə prosesi, qiymət/maliyyə modulu (tələb olunarsa), Excel
hesabatlarının birbaşa XLSX ixracı və yerləşdirmə zamanı təhlükəsizlik auditi.
Material şəkilləri nəzərdə tutulmur.
