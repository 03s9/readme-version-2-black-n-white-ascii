# HANDOFF — vídeo → ASCII → quadrinhos
> Último agente: claude@2026-11-30 (sessão do redesign 'worn')

- **Meta:** página `/knights/` (GitHub Pages) com hero (3 cavaleiros em ASCII, chuva, faíscas) + rolagem com 3 quadros de vídeo em ASCII estilo quadrinho.
- **Feito:** `scripts/video_to_ascii.py` (conversor, `--pin` baixa do CDN do Pinterest), `docs/knights/index.html` (hero + `.comic`), `docs/knights/v1..v3.json`, nav reduzida a cursor e cat × butterfly.
- **Ordem dos quadros (confirmada vendo os frames):** 1 `46e6fae9…` cavaleiro de pé de costas olhando o horizonte; 2 `e961247c…` ajoelhado na espada ("morrendo"); 3 `d8833f64…` deitado entre flores (vertical).
- **Fontes locais:** `assets/src/pin-{1,2,3}.mp4` (gitignored). Regerar: ver `video-ascii-comic/README.md`.
- **Testes:** só Chrome headless (sem erros de JS, layout ok em 1280×800). FPS em GPU real e toque **não medidos**.
- **Design 'worn' (branch design/worn-comic):** quadros = filme sobre papel velho rasgado (clip-path com semente, grão, vincos, manchas, fitas, legenda tipo máquina de escrever, SFX carimbado). Prévia: `assets/knights-chapter.jpg`; OG da página: `docs/knights/og.jpg`.
- **Bordas botânicas (branch design/botanical-borders):** rosas/folhas recortadas da gravura, tulipa e margarida em SVG, papel queimado, musgo procedural; sprites por quadro na camada `.bot`. Gerador: `scripts/gen_hq_borders.py`; ativos: `docs/knights/b/` (~0,8 MB).
- **Removido a pedido (design/remove-paper-skins):** skins de papel (paper/scrap/burn/tape), quadro p4 com a frase "…e o campo continuou florindo". Layout: p1 largo; p2 ao lado do p3 vertical. Flores/musgo mantidos (se quiser tirar também, é só apagar a camada `.bot`).
- **Riscos:** direitos dos vídeos (Pinterest); JSONs ≈1,8 MB no total; silhuetas lidas como "negativo" (rampa de densidade em vídeo escuro).
- **Premissas:** "aba" = seção/rolagem; legendas e balão em PT foram escritos por mim (texto livre, troque à vontade).
- **Imperfeito:** riscos diagonais ainda parecem rachaduras; o desgaste escurece o ASCII (pesado, talvez demais); mobile 390px só conferido por captura; FPS não medido (flicker de opacidade sobre canvas animado).
- **Pendente (bordas):** musgo em tufos redondos (parecem pompons); cantos densos; tulipa e margarida só razoáveis; **autoria/licença das 3 fontes não verificada** (Freepik exige autor; ver b/CREDITS.md).
- **Próximo passo:** o usuário olhar no Pages, ajustar `--gamma/--cols` por vídeo e os textos dos quadros; se quiser, loop suave (cross-fade) e mais um quadro.
