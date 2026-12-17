import os
import tempfile

# Testler gerçek veritabanını bozmasın diye geçici dosya kullanır.
os.environ["KK_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
