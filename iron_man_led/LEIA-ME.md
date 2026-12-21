# Iluminação dos olhos: suportes LED magnéticos v3

## Ficheiros
| Ficheiro | O que é |
|---|---|
| `Base_iman_direita.stl` / `Base_iman_esquerda.stl` | Base que cola na Face-black (a face de baixo copia a curvatura da moldura) |
| `Suporte_LED_direito.stl` / `Suporte_LED_esquerdo.stl` | Suporte amovível: LED 5 mm, resistência, íman, pala de luz |
| `Suportes_LED_v3_placa_completa.stl` | As 4 peças já arrumadas numa placa |
| `IronMan_olhos_LED_montagem.blend` | Montagem completa (Face-black, olhos, bases, suportes, LEDs, luzes, câmara) |
| `render_tras.png`, `render_lado.png` | Renders com LEDs acesos |

Todas as peças já estão na orientação de impressão.

## Impressão (PLA preto, bico 0,4, sem suportes)
- Altura de camada 0,12 mm (0,16 também serve), 3 paredes e 100 % de enchimento (as peças são pequenas).
- **Sem suportes.** Todas as cavidades abrem para cima ou para a mesa. Os tetos dos furos do íman e do pino são pontes curtas.
- Base: a face plana de encaixe vai para a mesa e a face curva fica para cima. A peça é pequena (≈ 59 mm²), por isso usa brim ou "mouse ears".
- Suporte: o topo plano vai para a mesa, e o berço do LED e o pino ficam para cima.

## Medidas principais
- Altura máxima do suporte acima da moldura: **6,4 mm** (o conjunto anterior somava 3 + 8 = 11 mm).
- Base: 11,8 × 6,3 mm, com 2,2 a 2,8 mm de espessura. É conforme à moldura, porque foi gerada por booleana contra o modelo real da Face-black.
- Suporte: 20,8 × 13,7 × 5,1 mm.
- Íman 6×2: alojamento de Ø 6,15 mm. Na base tem 1,6 mm de fundo, por isso o íman fica 0,4 mm saliente e serve de pino de centragem. No suporte tem 2,5 mm de fundo, com o íman colado no fundo do alojamento.
- Pino de posicionamento Ø 2,4 mm (furo Ø 2,6 mm). Com o íman, impede a rotação.
- Furo do LED Ø 5,2 mm com encaixe de pressão (abertura de 4,8 mm) e ranhura para o rebordo de 5,8 mm.
- Ranhura da resistência 2,9 mm de largura, com a resistência na vertical atrás do LED. A saída dos 2 fios é para o lado da têmpora.

## Montagem
1. Cola os íman nas bases com cianoacrilato (CA). **Verifica a polaridade** com o íman do suporte antes de a cola secar.
2. Cola o outro íman no fundo do alojamento do suporte.
3. Encaixa o LED no berço: o rebordo entra na ranhura e a cúpula fica virada para o centro da máscara.
4. Dobra os terminais e solda a resistência no ânodo (terminal longo). A resistência fica na ranhura vertical.
5. Monta a base no suporte (fica presa pelo íman e pelo pino). Põe cola na face curva da base e pressiona o conjunto na moldura. O suporte serve de gabarito.
6. Com a cola seca, retira o suporte. Daqui em diante sai e entra pelo íman.

## Elétrica
USB 5 V, um LED UV e uma resistência de 100 Ω por olho, os dois ramos em paralelo.
Com Vf ≈ 3,2–3,4 V, a corrente fica em ≈ 16–18 mA por LED e a resistência dissipa ≈ 30 mW (uma de 1/4 W chega bem).

## Posição da luz
O LED fica na ponta exterior do olho (lado da têmpora), com o eixo alinhado com o plano do olho.
A luz entra pela aresta do olho e varre a face de trás em ângulo rasante, em direção ao centro.
A pala superior tapa a luz que iria para o lado da cara. Bloqueia todos os raios que sobem mais de ≈ 17° em direção a quem usa a máscara.
