# AIONEX Kronos – sanal araştırma

Mevcut 8 kural tabanlı ajan korunur. Kronos yeni bir tahmin katmanıdır: en fazla 512 kapanmış 5 dakikalık mum (borsa sınırı nedeniyle en az 200), 24 ileriki mum, 100 ayrı model örneği. Yükseliş örnek payı, %10/%50/%90 kapanış yolları, hedef/stop sırası ve yaklaşık net getiri kayda girer. Bunlar kalibre edilmiş olasılık veya kesin gelecek değildir.

## Windows PowerShell (repo klasöründe)

Kronos açık kaynak modelini doğrudan resmi kaynaktan kurun. Üçüncü taraf Astra deposu çalıştırılmaz.

```powershell
git clone https://github.com/shiyu-coder/Kronos.git .kronos-source
git -C .kronos-source checkout --detach 67b630e67f6a18c9e9be918d9b4337c960db1e9a
# AIONEX Desktop daha önce çalıştırılmış olmalıdır.
.\.desktop-venv\Scripts\python.exe -m pip install -r requirements-kronos.txt defusedxml
$env:KRONOS_PATH = (Resolve-Path .kronos-source).Path
$env:AIONEX_KRONOS_MODE = "shadow"
.\AIONEX-Desktop.bat
```

İlk model çalışmasında Hugging Face ağı gerekir. CPU varsayılandır; 100 yolun hesabı yavaş olabilir. Mevcut tarayıcı açık pozisyon fiyatlarını izlemeyi sürdürür; 8 borsa arasından aynı anda yalnızca bir tahmin işi çalışır. Mevcut stratejinin yön sinyali verdiği adaylar hesaplanır, her coin için anında sonuç beklenmemelidir. Eski sonuçlar yeni mum için kullanılmaz. Spot veya emtia verisi bu modüle bağlanmadı.

Modlar: kapalı (varsayılan), shadow (kararı değiştirmez), paper_gate (sadece yeni sanal girişleri veto eder veya boyutu düşürür). Model yoksa paper_gate giriş yapmaz. Mevcut stop ve portföy risk limitleri değişmez. Telegram mevcut sanal işlem bildirimi yolunu kullanır. Grafik ve telemetri yalnızca model gerçekten sonuç döndürdüğünde dolacaktır.

## Tarihsel karşılaştırma

Kesintisiz, artan ve kapanmış 5 dakikalık mumları bir CSV dosyasında `timestamp,open,high,low,close,volume` başlıklarıyla saklayın. Timestamp UTC Unix milisaniye olmalı. Aylarca veride ilk çalışma ciddi zaman alabilir.

```powershell
.\.desktop-venv\Scripts\python.exe -m v4.kronos_backtest candles.csv --max-windows 20
```

Tüm pencere için --max-windows parametresini kaldırın. Mevcut sinyal, Kronos ve blok-bootstrap rastgele karşılaştırması; aynı komisyon ve kayma varsayımıyla sonuç verir. Aynı mumda stop ve hedef görülürse önce stop varsayılır. Funding, tüm portföy eşzamanlılığı, gerçek emir yürütmesi ve eğitim verisi örtüşmesi ölçülmez. Backtest başarılı olsa bile gerçek işlem izni verilmez.

Kaynak: https://github.com/shiyu-coder/Kronos (MIT); Hugging Face NeoQuasar/Kronos-small. Bağımsız örnekleme yöntemi için ayrıca https://github.com/roan-maverick/GPT-6.3-Astra-Kronos-Trader incelendi. GPT-6.3 Astra çağrısı veya garantili doğruluk iddiası yoktur.
