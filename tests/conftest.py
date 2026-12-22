import os
import tempfile

# Testler gerçek veritabanını bozmasın diye geçici dosya kullanır.
os.environ["KK_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
# Testler tek adresten dakikada yüzlerce istek atar; sınırlar tests/test_guvenlik.py içinde açılır.
os.environ["ISTEK_SINIRI"] = os.environ["YAZMA_SINIRI"] = "0"
