<?php
/*
 * موقع صيدلية بـ Laravel
 * التشغيل (من داخل C:\xampp\htdocs، مع تشغيل MySQL من XAMPP):
 *     php setup.php
 */

/* ============ عدّل معلوماتك هنا فقط ============ */
$info = [
    'name'     => 'صيدلية الشفاء',
    'about'    => 'أدوية ومستلزمات صحية، واستشارة الصيدلاني عند الحاجة.',
    'address'  => 'اكتب العنوان هنا',
    'phone'    => '0000 000 000',
    'hours'    => 'يومياً من 9 صباحاً حتى 10 مساءً',
    'currency' => 'ل.س',
    // كل سطر: [اسم الدواء, وصف قصير, التفاصيل, السعر]
    'medicines' => [
        ['باراسيتامول 500', 'مسكّن للألم وخافض للحرارة', 'اقرأ النشرة المرفقة واستشر الصيدلاني قبل الاستخدام.', 5000],
        ['فيتامين C', 'مكمّل غذائي', 'أقراص فوّارة. استشر الصيدلاني إذا كنت تتناول أدوية أخرى.', 12000],
        ['محلول ملحي للأنف', 'لترطيب الأنف', 'بخاخ محلول ملحي للاستخدام الأنفي.', 8000],
    ],
];
$dbName  = 'pharmacy_web2';
$project = 'pharmacy_web2';
/* ================================================ */

function run($cmd) {
    echo "\n> $cmd\n";
    passthru($cmd, $code);
    if ($code !== 0) exit("\nتوقف التنفيذ بسبب خطأ في الأمر السابق.\n");
}
function put($path, $text) {
    if (!is_dir(dirname($path))) mkdir(dirname($path), 0777, true);
    file_put_contents($path, $text);
}

if (!extension_loaded('pdo_mysql')) exit("فعّل إضافة pdo_mysql في ملف php.ini\n");
try {
    $pdo = new PDO('mysql:host=127.0.0.1;port=3306', 'root', '');
    $pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
    $pdo->exec("CREATE DATABASE IF NOT EXISTS `$dbName` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci");
} catch (PDOException $e) {
    exit("تعذّر الاتصال بقاعدة البيانات. شغّل MySQL من XAMPP ثم أعد المحاولة.\n" . $e->getMessage() . "\n");
}

chdir(__DIR__);
if (!file_exists("$project/artisan")) run("composer create-project laravel/laravel $project");
chdir($project);

$env = file_get_contents('.env');
$env = preg_replace('/^#?\s*DB_(CONNECTION|HOST|PORT|DATABASE|USERNAME|PASSWORD)=.*\R?/m', '', $env);
$env .= "\nDB_CONNECTION=mysql\nDB_HOST=127.0.0.1\nDB_PORT=3306\nDB_DATABASE=$dbName\nDB_USERNAME=root\nDB_PASSWORD=\n";
file_put_contents('.env', $env);

put('config/pharmacy.php', "<?php\nreturn " . var_export($info, true) . ";\n");

put('database/migrations/2026_01_01_000000_create_medicines_table.php', <<<'CODE'
<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration {
    public function up(): void
    {
        Schema::create('medicines', function (Blueprint $table) {
            $table->id();
            $table->string('name');
            $table->string('summary');
            $table->text('content');
            $table->unsignedInteger('price');
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('medicines');
    }
};
CODE);

put('app/Models/Medicine.php', <<<'CODE'
<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

class Medicine extends Model
{
    protected $fillable = ['name', 'summary', 'content', 'price'];
}
CODE);

put('database/seeders/DatabaseSeeder.php', <<<'CODE'
<?php

namespace Database\Seeders;

use App\Models\Medicine;
use Illuminate\Database\Seeder;

class DatabaseSeeder extends Seeder
{
    public function run(): void
    {
        Medicine::truncate();

        foreach (config('pharmacy.medicines') as [$name, $summary, $content, $price]) {
            Medicine::create(compact('name', 'summary', 'content', 'price'));
        }
    }
}
CODE);

put('app/Http/Controllers/MedicineController.php', <<<'CODE'
<?php

namespace App\Http\Controllers;

use App\Models\Medicine;

class MedicineController extends Controller
{
    public function index()
    {
        $medicines = Medicine::all();

        return view('medicines.index', compact('medicines'));
    }

    public function show($id)
    {
        $medicine = Medicine::findOrFail($id);

        return view('medicines.show', compact('medicine'));
    }
}
CODE);

put('routes/web.php', <<<'CODE'
<?php

use App\Http\Controllers\MedicineController;
use Illuminate\Support\Facades\Route;

Route::get('/', [MedicineController::class, 'index']);
Route::get('/medicines/{id}', [MedicineController::class, 'show']);
CODE);

put('resources/views/layout.blade.php', <<<'CODE'
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ config('pharmacy.name') }}</title>
    <style>
        body { margin:0; font-family:Tahoma, sans-serif; background:#f3f8f6; color:#12332b; line-height:1.8; }
        header { background:#0b6b50; color:#fff; padding:36px 20px; }
        header h1, header p, main, footer { max-width:760px; margin-inline:auto; }
        header h1::before { content:"✚ "; color:#8ff0c4; }
        main, footer { padding:20px; }
        a { color:#0b6b50; }
        .item { display:flex; justify-content:space-between; gap:16px; background:#fff; padding:14px 18px; margin-bottom:10px; border-right:5px solid #2fbf87; }
        .price { white-space:nowrap; font-weight:bold; }
    </style>
</head>
<body>
    <header>
        <h1>{{ config('pharmacy.name') }}</h1>
        <p>{{ config('pharmacy.about') }}</p>
    </header>
    <main>@yield('content')</main>
    <footer>
        <p>العنوان: {{ config('pharmacy.address') }}<br>
        الهاتف: <bdi>{{ config('pharmacy.phone') }}</bdi><br>
        الدوام: {{ config('pharmacy.hours') }}</p>
    </footer>
</body>
</html>
CODE);

put('resources/views/medicines/index.blade.php', <<<'CODE'
@extends('layout')

@section('content')
    <h2>الأدوية المتوفرة</h2>
    @forelse ($medicines as $medicine)
        <div class="item">
            <div>
                <a href="{{ url('/medicines/'.$medicine->id) }}"><strong>{{ $medicine->name }}</strong></a>
                <div>{{ $medicine->summary }}</div>
            </div>
            <span class="price">{{ number_format($medicine->price) }} {{ config('pharmacy.currency') }}</span>
        </div>
    @empty
        <p>لا توجد أدوية بعد.</p>
    @endforelse
@endsection
CODE);

put('resources/views/medicines/show.blade.php', <<<'CODE'
@extends('layout')

@section('content')
    <h2>{{ $medicine->name }}</h2>
    <p>{{ $medicine->summary }}</p>
    <p>{{ $medicine->content }}</p>
    <p class="price">السعر: {{ number_format($medicine->price) }} {{ config('pharmacy.currency') }}</p>
    <a href="{{ url('/') }}">العودة إلى كل الأدوية</a>
@endsection
CODE);

run('php artisan config:clear');
run('php artisan migrate --force');
run('php artisan db:seed --force');

echo "\nجاهز! افتح http://127.0.0.1:8000  (للإيقاف: Ctrl + C)\n";
passthru('php artisan serve');