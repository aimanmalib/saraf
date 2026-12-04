# Saraf — ringkasan Bahasa Melayu

<a href="https://github.com/aimanmalib/saraf/releases/download/v1.0.0/saraf-demo.mp4">▶︎ Video demo, 113 s (Bahasa Inggeris)</a> · [English README](README.md) · <a href="docs/hantar/saraf-deck.pdf">Dek juri (PDF, Bahasa Inggeris)</a>

Saraf ialah kolam DEX ujian di Base Sepolia yang yuran dagangannya dipilih oleh rangkaian neural kecil. Rangkaian itu
berjalan **di dalam** kontrak reaktif di Reactive Lasna, bukan di pelayan.

- Setiap dagangan di kolam mengeluarkan peristiwa `SwapObserved` (rizab, saiz dagangan, cap masa blok).
- Kontrak reaktif mengemas kini ciri pasaran, menjalankan rangkaian neural integer, dan memilih satu daripada tiga
  tier yuran: tenang, biasa atau toksik.
- Bila tier berubah, callback menukar yuran kolam. Setiap keputusan direkod sebagai peristiwa `Decision` supaya
  boleh diaudit.
- Model baharu diterbitkan sebagai peristiwa on-chain (`ModelPublished`); kontrak reaktif menyemak cincangan,
  menukar model dan mengesahkannya dengan callback kedua.

Data latihan ialah **sintetik** (simulator berbenih dalam repo ini), bukan data pasaran sebenar. Rangkaian ujian
sahaja; tiada wang sebenar. Lesen MIT. Kod dan dokumen ditulis dengan bantuan AI (Claude Code) dan disemak serta
diuji oleh penulis.

Jalankan ujian luar talian: `bash scripts/gerbang-ujian.sh` (perlukan Foundry dan Python 3.10+).
