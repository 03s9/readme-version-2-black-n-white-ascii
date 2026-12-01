# Vídeo → ASCII → quadrinhos com rolagem

Receita reutilizável: pegar vídeos (arquivo, URL, `.m3u8`, Pinterest), convertê-los em dados ASCII compactos e
mostrá-los como quadros de quadrinho que animam ao rolar a página. Exemplo vivo: `docs/knights/` (seção "Capítulo único").

## Peças

| Peça | Arquivo | Papel |
| --- | --- | --- |
| Conversor | `scripts/video_to_ascii.py` | vídeo → JSON (`cols`, `rows`, `fps`, `ramp`, `tint`, `frames`) |
| Página | `docs/knights/index.html` | hero com chuva e faíscas + seção `.comic` com um `<canvas data-src="vN.json">` por quadro |
| Dados | `docs/knights/v1.json … v3.json` | saída do conversor (≈600 KB cada, o servidor comprime) |
| Fontes | `assets/src/pin-*.mp4` | **não vão para o Git** (`.gitignore`); baixe de novo com `--pin` |

## Usar

```bash
pip install pillow numpy          # e ffmpeg/ffprobe no PATH
# arquivo, URL ou .m3u8 que o ffmpeg abra:
python3 scripts/video_to_ascii.py clip.mp4 --cols 130 --out docs/knights/v1.json
# Pinterest: o nome do .m3u8 baixado (sem extensão) é o hash do vídeo
python3 scripts/video_to_ascii.py --pin 46e6fae94cbad6beda56f528996d45ef --cols 130 --out docs/knights/v1.json
```

Parâmetros que mudam o resultado:

- `--cols` grade horizontal (linhas saem do aspecto do vídeo × 1,9). Paisagem 130, retrato 72 funcionou bem. Mais colunas = mais detalhe e mais KB.
- `--fps` e `--max-sec` (padrão 12 e 8 s) controlam o número de quadros (peso do JSON).
- `--gamma` < 1 levanta sombras (vídeo escuro). `--black/--white` são os percentis do auto-levels (uma curva para o clipe todo, sem "pulsar").
- `--stability` (0,6): EMA + glifo "segurado" com histerese (a alavanca que evita o ASCII "formigar").
- `--font` precisa ser uma fonte monoespaçada local; a rampa é calibrada pela cobertura de tinta medida nela.

## Formato dos dados

`frames` é base64 de `n × rows × cols` bytes (nível de tom 0…`levels-1`); `ramp[nível]` é o glifo. `tint` é base64 de
`rows × cols` bytes (0…63, 4 níveis por canal) com a cor média da célula, fixa. A página desenha `ramp[nível]` com cor
`nível × (0,6 + 0,4 × tint)`.

## Na página

1. Um `<figure class="panel">` por vídeo, com `<canvas data-src="vN.json">`, legenda (`.cap`) e efeito sonoro (`.sfx`).
2. O script no fim do HTML carrega cada JSON, ajusta o canvas à largura (célula = largura / `cols`, altura = célula × 1,9) e
   só anima o quadro visível (`IntersectionObserver`). `prefers-reduced-motion` mostra um quadro parado.
3. Passar o mouse acende e embaralha as células perto do cursor.
4. O hero (canvas fixo) pausa quando a rolagem passa da primeira tela.

## Visual: filme velho sobre papel rasgado

O visual dos quadros em `docs/knights/index.html` (script "wear" no fim do arquivo + CSS `.panel`, `.paper`, `.wear`, `.grain`):

- Cada quadro ganha por JS um papel de fundo cinza-creme manchado, girado -0,8° a +0,9°, com **borda rasgada** feita por `clip-path: polygon()` com semente por índice (≈60 pontos por lado, jitter 0,3–1,4%, mordidas ocasionais), mais um retalho escuro atrás e uma sombra preta suave.
- Desgaste por camada `.wear`: vinheta funda, manchas (multiply), vincos, riscos verticais, poeira e fitas adesivas. Um único grão `feTurbulence` (data-URI) em `.comic`, animado com `steps()`; os quadros tremem de opacidade (0,94–1) devagar.
- Legenda = tira de papel com texto de máquina de escrever (tinta `#1a1713`, contraste ≈8:1); efeito sonoro = carimbo gasto (máscara de ruído), sem animação de desenho animado; balão = bilhete datilografado.
- Regras do ui-ux-pro-max respeitadas: `prefers-reduced-motion` zera as animações, sem scroll-jacking, sem fontes externas, camadas decorativas `aria-hidden` e `pointer-events:none`.
- Para outro clima, troque a cor do papel e a rampa de manchas; os filtros pesados (`feDisplacementMap`) ficaram de fora por custo.

## Bordas botânicas (flores e musgo)

`scripts/gen_hq_borders.py` gera os recortes em `docs/knights/b/` a partir de três imagens suas (ficam em `assets/src/`, fora do Git):
rosas e folhas cortadas de uma gravura (flood fill do fundo, círculo irregular com borda suave, tinta preta e papel creme), borda queimada rasgada e
textura de papel de uma folha queimada, e manchas de musgo procedurais (ruído + cor da foto, dessaturada). Tulipa e margarida são SVG desenhados à mão no mesmo estilo de gravura.
No HTML, o script "worn comic decor" cria por quadro uma camada `.bot` com sprites espalhados pelo perímetro (semente por índice, cantos com rosa grande + folhas, musgo na borda de baixo) e refaz tudo ao redimensionar.
Créditos e licenças em `docs/knights/b/CREDITS.md` (autoria das fontes ainda a confirmar).

> Atualização: as "skins" de papel (papel queimado, retalhos, tiras de borda, fitas) e o balão "…e o campo continuou florindo" foram removidos. Ficam o grão, o desgaste, as legendas em tira, as flores e o musgo. `gen_hq_borders.py` ainda sabe gerar `paper-tex.jpg` e `burn-edge.png`, mas a página não os usa mais.

## Armadilhas

- `.m3u8` baixados do Pinterest são só a lista mestra (URIs relativas): sem a rede não há vídeo. O CDN público serve
  `https://v1.pinimg.com/videos/iht/expMp4/<h0:2>/<h2:4>/<h4:6>/<hash>_720w.mp4` (o caminho `mc/…` dá 403).
- Redimensionar apaga o canvas: o player repinta na hora (inclusive fora da tela), senão quadros não visíveis ficam pretos até entrarem.
- Os vídeos não fecham em loop limpo; o player apenas reinicia. Para emenda suave, funda a cauda na cabeça antes de converter (veja `scripts/gen_ascii_galaxy.py`).
- Direitos: os vídeos do exemplo vêm do Pinterest e não são seus. Os JSONs são uma conversão muito transformada, mas decida se
  quer publicá-los.
- Vídeo escuro + rampa de densidade = silhueta escura sobre céu claro (lê como "negativo"). Se quiser o inverso, inverta os níveis no conversor.

## Testar

```bash
python3 -m http.server 8772 --directory docs   # abra http://localhost:8772/knights/ e role
```
