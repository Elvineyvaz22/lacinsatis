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
- Əvvəl layihə yaradılır. Material kataloqunda layihədə istifadə edilə biləcək
  materiallar əl ilə və ya Excel/CSV faylı ilə qeyd edilir. Kataloqda olmaq
  faktiki stokda olmaq demək deyil; kataloq idxalı qalıq və mədaxil yaratmır.
- Əl ilə əlavə edərkən material adı və ölçü vahidi vacibdir, kod boş olduqda
  avtomatik yaradılır. Eyni kod müxtəlif layihələrdə fərqli qalıqla istifadə
  olunur. Kateqoriya və minimum hədd kataloqda ümumidir. “Material əlavə et”
  pəncərəsində mövcud kateqoriyanı seçmək və ya “Yeni kateqoriya” ilə yeni ad
  yazmaq olar. Yeni kateqoriya material saxlanıldıqdan sonra seçimdə görünür.
- Planlaşdırılan miqdar hər layihə-material üçün ayrıca, seçimli göstəricidir.
  “Plan” düyməsi ilə sonradan dəyişdirilə bilər. Minimum qalıq həddi əvvəlki
  kimi ümumi aşağı-qalıq xəbərdarlığıdır; plan faktiki stok və tələbnamə yaratmır.
  Kataloqda faktiki daxil olan, istifadə olunan (birbaşa istifadə + podratçıya
  xalis təhvil), o cümlədən podratçıya təhvil, faktiki qalıq, gətirilməsi
  qalan və istifadəsi qalan miqdar göstərilir.
  Gətirilməsi qalan = maksimum(0, plan − istifadə − faktiki qalıq);
  istifadəsi qalan = maksimum(0, plan − istifadə). Podratçıdan qaytarılma
  istifadədən çıxılır və faktiki qalığı artırır; eyni təhvil iki dəfə sayılmır.
  Yolda olan miqdar yalnız faktiki qəbulda qalıq sayılır.
  Köhnə materialların planı təyin edilməyib; mövcud qalıqlar dəyişmir.
- Excel/CSV: material adı və ölçü vahidi vacibdir; kod, kateqoriya, planlaşdırılan
  miqdar və minimum qalıq həddi seçimlidir. İngiliscə
  `code,name,category,unit,planned_quantity,minimum` və ya Azərbaycan dilində
  `Kod,Material adı,Kateqoriya,Ölçü vahidi,Planlaşdırılan miqdar,Minimum qalıq həddi`
  başlıqları qəbul edilir.
  Sütun sırası sərbəstdir. Köhnə `stock` sütununda müsbət miqdar qəbul edilmir;
  faktiki mədaxil başqa əməliyyatdır. Eyni layihədə təkrar material bütün
  idxalı dayandırır. Maksimum 2000 material və 5 MB fayl.
- Anbar müdiri layihə üzrə kataloqdan tələbnamə yaradır. Podratçı bu mərhələdə
  seçilmir. Materiallar kateqoriyaya, ada və koda görə axtarılır, hər səhifədə
  50 material göstərilir. İşarələnmiş materialların miqdarı filtr və səhifə
  dəyişəndə saxlanılır; “Seçilənlər” bölməsindən yoxlanılır. Bir tələbnamədə
  maksimum 200 material ola bilər. Layihə dəyişəndə seçimlər təsdiqlə sıfırlanır.
  Açıq tələbnamələr üzrə faktiki stok əvvəl yaranan tələbdən
  başlayaraq bölünür, eyni stok iki açıq tələbə hesablanmır.
- Təchizatçı hər layihə üzrə avtomatik çatışmazlığı görür. Həmin layihəyə
  yolda olan transfer və açıq satınalma sifarişləri yeni alınmalı miqdarı azaldır,
  amma faktiki qalıq yalnız qəbul zamanı artır.
- Təchizatçı tələbnaməni açır, "Material seç və göndər" düyməsi ilə alınan
  materialları işarələyir, hər sətirdə göndərilən miqdarı və AZN ilə vahid
  qiymətini (2 onluq rəqəm), satıcı adını və faktura nömrəsini ayrıca daxil
  edir. Əvvəlki satıcı adları təklif kimi göstərilir; yenisini yazmaq olar.
  “Satıcı əlavə et” ilə eyni material müxtəlif satıcılar arasında bölünür.
  Bütün satıcılar üzrə bir materialın cəmi alınmalı miqdarı keçə bilməz.
  Hər alış sətri ayrıca qiymət və faktura ilə bir TG göndərişinə bağlanır;
  anbar müdiri qəbulda satıcını və TS nömrəsini görür.
  Bir cavabda maksimum 200 alış sətri seçilə bilər. Alınıb yola salınan
  material "Yoldadır", hələ alınması sifariş edilən material "Sifariş edilib"
  kimi görünür. Gözlənilən tarix, satıcı və faktura seçimlidir.
  Qiymət və cəmi sifariş məbləği saxlanılır; ödəniş uçotu deyil.
- Hər cavab ilkin tələbnaməyə bağlı ayrıca TG nömrəli qrupa yazılır. Anbar
  müdiri eyni tələbnamədə tələb, faktiki qalıq, sifarişdə, cəmi göndərilib,
  yolda, qəbul edilib və alınmalı miqdarları görür. Qalan tələb avtomatik açıq
  qalır. Satınalmalar və transferlər başqa açıq tələbnamədə iki dəfə hesablanmır.
  Anbar müdiri hər göndərişi tam və ya qismən qəbul edə bilər; göndərilməmiş
  yeni satınalma qəbula açılmır. Yalnız faktiki qəbul edilən miqdar stok artırır.
  Təhvil sənədinin nömrəsi və qeyd məcburi deyil. Qəbul edən istifadəçi və
  qəbul tarixi avtomatik tarixçəyə yazılır.
  Tələbnamə və ona bağlı satınalmalar Excel (.xlsx) formatında ixrac oluna bilər.
  “Çap et / PDF” düyməsi ilkin tələb miqdarı və cari təchizat vəziyyəti olan
  ayrıca çap görünüşü açır. Təchizatçı göndərişi təsdiqlədikdə TG nömrəli
  sənəd avtomatik açılır, Excel və çap/PDF mümkündür. Anbar müdiri eyni sənədi
  tələbnamənin göndəriş tarixçəsindən və gözlənilən mallardan aça bilər.
  Hər qismən göndəriş ayrı TG nömrəsi alır. Sənədə yalnız yola salınan
  sətirlər daxil olur; sifarişdəki, göndərilməmiş mallar daxil edilmir.
  Tələbnaməsiz və ayrıca yola salınan sifarişlər TS sənədi ilə açılır.
  PDF birbaşa yüklənir və ya brauzerin çap pəncərəsində saxlanılır; sənəd faktiki qəbul deyil.
- Satınalmalar / Gözlənilən mallar bölməsində “Satınalma hesabatı” düyməsi var.
  Layihə, kateqoriya, material adı/kodu, dəqiq material, status və tarixə görə
  filtr tətbiq olunur (göndəriş tarixi, göndərilməyibsə sifariş tarixi; Bakı
  vaxtı). Material üzrə cəmi və sifariş tarixçəsi yalnız seçilmiş sətirlərdən
  hesablanır. PDF və Excel eyni seçilmiş sifarişləri birbaşa yükləyir;
  çap düyməsi də mövcuddur. PDF maksimum 5000 sifariş sətrini əhatə edir. Müxtəlif ölçü vahidləri birləşdirilmir.
  Ləğv olunmuş sifarişlərin qəbul edilməmiş hissəsi məbləğə daxil edilmir.
- Satınalma sifarişi bir layihəyə bağlıdır. Anbar müdiri faktiki gələn materialı
  həmin layihəyə mədaxil edir. Başqa layihədə olan stok avtomatik sayılmır.
- Layihələrarası transfer: mənbə qalığı göndəriş zamanı azalır, təyinat qalığı
  yalnız faktiki qəbulda artır. Tam/qismən qəbul, fərq qeydi və yolda qalıq saxlanılır.
- Material layihəyə gəldikdən sonra Anbar müdiri podratçı şirkəti seçərək
  materialları təhvil verir. Şirkət, layihə, material, miqdar, təhvil alan şəxs,
  sənəd, tarix və təhvil verən saxlanılır. Təhvil faktiki layihə qalığını azaldır;
  kataloqda mövcud, amma stokda olmayan material verilə bilməz.
  Podratçılar bölməsində hər PT təhvilinin siyahısında və detallı səhifəsində
  “PDF yüklə” düyməsi var. A4 sənədində layihə, podratçı, təhvil alan/verən,
  tarix, materiallar, ilkin, qaytarılan və xalis miqdar, qeyd və imza xanaları
  göstərilir. PDF yükləmək qalıqları dəyişmir.
- Podratçıya təhvil istəyən zaman tələbnaməyə bağlana bilər. Bağlı təhvilin
  xalis miqdarı artıq təmin edilmiş tələb kimi hesablanır. Podratçının qaytardığı
  faktiki miqdar ilkin layihəyə mədaxil olunur. Podratçı hesabı və onun öz
  sərfiyyatının ayrıca izlənməsi nəzərdə tutulmur; xalis verilən miqdar görünür.
- Tələbnaməni lazım olan materiallar layihədə mövcud və ya bağlı podratçıya
  təhvil veriləndə tamamlamaq olar. Tamamlanmış tələbnamə yeni çatışmazlıq
  hesabına daxil deyil. Sahədə birbaşa sərfiyyat “İstifadə” ilə qeyd edilir.
- Layihə qalıqları, material hərəkətləri və podratçı təhvilləri üzrə CSV hesabatları.

## Rollar
Yeni hesablar üçün yalnız üç rol mövcuddur:
- Super Admin: bütün əməliyyatlar, layihələr, istifadəçilər və rol dəyişiklikləri.
- Anbar müdiri: material kataloqu və idxal, mövcud layihələr üzrə
  tələbnamə, tamamlanma, transfer, sahədə faktiki qəbul və fərq qeydi,
  podratçı şirkətləri, material təhvili/qaytarılması, layihədə material istifadəsi
  və əməliyyat tarixçəsi. Layihə və istifadəçi yaratmır; ümumi hesabatlar
  Super Admin panelində qalır. Sərbəst mədaxil edə bilməz: yalnız sistemdə
  göndərilmiş materialın faktiki qəbulunu təsdiqləyir.
- Təchizatçı: İcmal, Tələbnamələr, Satınalmalar və Layihələr. Tələbnamələrə
  qiymətli, qismən və ya tam göndəriş cavabı vermək, satınalma sifarişləri
  yaratmaq/ləğv etmək, yola salmaq və Excel ixracı; layihə qalıqları və
  material kataloqu yalnız baxış üçündür. Faktiki mədaxili anbar müdiri qeyd edir.

Anbar müdirinin sol menyusunda altı əsas bölmə var:
İcmal, Materiallar, Layihələr, Tələbnamələr, Satınalmalar və Podratçılar.
Layihələr bölməsində Qalıqlar, Transferlər və Hərəkətlər alt bölmələri,
Satınalmalar bölməsində isə Satınalma hesabatı alt bölməsi yerləşir.
Satınalma üzrə faktiki tam/qismən mədaxil Satınalmalar bölməsindən
həyata keçirilir ("Materialları qəbul et" düyməsi). Satınalma yaratmaq və ləğv etmək yalnız Super Admin və
Təchizatçıya aiddir. Layihələri yalnız Super Admin yaradır. Mövcud layihələr,
istifadəçilər və material tarixçələri dəyişdirilmir.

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
  Köhnə kataloq əlaqələri yeni layihə-material cədvəlinə keçirilir, qalıq
  yaradılmır və heç bir köhnə qalıq layihəyə avtomatik bölüşdürülmür.
- Göndərilməmiş açıq köhnə tələbnamələr layihə əsaslı tələbnaməyə çevrilir.
  Əvvəldən göndərilmiş hissəsi olan açıq tələbnamənin qalan tələbi “Qalan ehtiyacı
  keçir” ilə yeni tələbnaməyə köçürülür; köhnə faktiki qəbullar davam edə bilər.
- Köhnə layihəsiz satınalmada ilk yeni qəbul zamanı layihə seçilməlidir.
  Əvvəl qəbul edilmiş miqdarın tarixi stok qeydləri dəyişdirilmir.
- Mövcud satınalmalar saxlanılır. Köhnə alışlarda bilinməyən qiymətlər və
  göndəriş tarixləri boş qalır, uydurulmur; əvvəlki sifarişlərin qəbulu
  mümkündür. Yeni alışların qiyməti məcburidir.

## Test
`python -m unittest discover -s tests -v`

`node tests/test_ui.cjs` — interfeys şablonlarının rol və qəbul miqdarı testi.

## Növbəti mərhələ
Göndəriş fərqinin araşdırılması/yekun bağlanması, sənəd əlavələri,
istifadəçi redaktəsi
və parol yeniləmə prosesi, ödəniş/maliyyə uçotu (tələb olunarsa), digər
hesabatların XLSX ixracı və yerləşdirmə zamanı təhlükəsizlik auditi.
Material şəkilləri nəzərdə tutulmur.
