# Saraf — ringkasan Bahasa Melayu

<a href="https://youtu.be/YMeE5X6aZBI">▶︎ Video demo, 113 s (Bahasa Inggeris)</a> · <a href="https://github.com/aimanmalib/saraf/releases/download/v1.0.0/saraf-demo.mp4">fail MP4</a> · [English README](README.md) · <a href="docs/hantar/saraf-deck.pdf">Dek juri (PDF, Bahasa Inggeris)</a> · <a href="https://aimanmalib.github.io/saraf/web/">Halaman keputusan hidup</a> (BM + EN; setempat: `python3 -m http.server 8000` dari akar repo, buka `/web/`)

Saraf ialah kolam DEX ujian di Base Sepolia yang yuran dagangannya dipilih oleh rangkaian neural kecil. Rangkaian itu
berjalan **di dalam** kontrak reaktif di Reactive Lasna, bukan di pelayan.

- Setiap dagangan di kolam mengeluarkan peristiwa `SwapObserved` (rizab, saiz dagangan, cap masa blok).
- Kontrak reaktif mengemas kini ciri pasaran, menjalankan rangkaian neural integer, dan memilih satu daripada tiga
  tier yuran: tenang, biasa atau toksik.
- Bila tier berubah, callback menukar yuran kolam. Setiap keputusan direkod sebagai peristiwa `Decision` supaya
  boleh diaudit.
- Model baharu diterbitkan sebagai peristiwa on-chain (`ModelPublished`); kontrak reaktif menyemak cincangan,
  menukar model dan mengesahkannya dengan callback kedua.

Data latihan ialah **sintetik** (simulator berbenih dalam repo ini), bukan data pasaran sebenar. Bila berat yang sama
dimainkan semula (baca sahaja, tanpa latihan semula) atas swap sebenar sebuah kolam Uniswap V2 di Ethereum mainnet,
model membaca hampir setiap swap sebagai tenang dan belum memisahkan aliran bermaklumat; angka penuh dalam
[`docs/evidence/real.md`](docs/evidence/real.md) (Bahasa Inggeris). Rangkaian ujian
sahaja; tiada wang sebenar. Lesen MIT. Kod dan dokumen ditulis oleh ejen AI (Claude Code) di bawah
peraturan penulis dan disemak oleh suite ujian serta CI. Suara filem demo ialah klon AI suara penulis sendiri.

Apa yang sudah wujud: beberapa penyertaan lain dalam buildathon ini juga menjalankan rangkaian kecil dalam
`react()`, dan sekurang-kurangnya satu turut menetapkan yuran kolam. Tambahan Saraf: berat model diterbitkan sebagai
peristiwa on-chain, disemak dengan cincangannya dan ditukar oleh kontrak reaktif, dengan callback kedua yang merekod
model mana yang hidup; rangkaian Solidity dan rujukan Python sama bit demi bit pada setiap vektor ujian.

Jalankan ujian luar talian: `bash scripts/gerbang-ujian.sh` (perlukan Foundry dan Python 3.10+).
