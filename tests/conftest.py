import os
import tempfile

# Testler gerçek veritabanını bozmasın diye geçici dosya kullanır.
os.environ["KK_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
# Testler canlı demo modunda çalışmaz (Render'da RENDER=true olsa bile); demo testleri bunu kendisi açar.
os.environ["KK_DEMO"] = "0"
