# KAMA CLOUD ELASTIC 2.0 — FactorChatGPT

**Stato: integrazione di ricerca in corso. Non è un segnale operativo e non è promosso.**

## Gerarchia e versionamento

PredictorChatGPT è il repository master e la fonte normativa dell'algoritmo. Questa integrazione FactorChatGPT deve replicare le definizioni congelate in [PredictorChatGPT — protocollo KAMA Cloud Elastic 2.0](https://github.com/Giorgiogoldoni/PREDICTORCHATGPT/blob/main/docs/KAMA_CLOUD_ELASTIC_2_0.md). Ogni modifica alle regole deve prima essere validata e versionata nel master; FactorChatGPT non può divergere autonomamente.

## Obiettivo

Applicare KAMA CLOUD ELASTIC 2.0 all'universo degli ETF fattoriali del repository: Equal Weight, Momentum, Value, Quality e High Dividend. Il modello è un esperimento distinto dai moduli Factor già esistenti (Kamal5, momentum, classificazione e strategia ibrida). Non modifica né sostituisce tali moduli.

## Definizioni congelate (replica del master)

- Componenti della nuvola: 19 KAMA con periodi 5, 10, ..., 95.
- Larghezza: `log(max(KAMA_5...KAMA_95) / min(KAMA_5...KAMA_95))`.
- Colore: breadth delle pendenze logaritmiche a 5 sedute. VERDE se almeno il 60% delle componenti valide sale; ROSSO se almeno il 60% scende; servono almeno 15 componenti valide. Negli altri casi il colore è NEUTRO.
- Primo restringimento confermato: prima chiusura con larghezza inferiore alla seduta precedente, dopo un massimo locale di larghezza confermato senza usare dati futuri.
- Segnale alla chiusura; esecuzione all'apertura della seduta successiva.

## Entrate — variante master two_25

1. **25%** al primo restringimento confermato mentre la nuvola è ROSSA.
2. **25%** al successivo restringimento mentre la nuvola resta ROSSA. Se la larghezza si espande, la seconda tranche resta in attesa; può essere eseguita soltanto su un successivo restringimento in fase rossa.
3. **50 punti percentuali aggiuntivi** al passaggio confermato della nuvola al VERDE, sommati alla posizione effettivamente costruita nella fase rossa e con tetto massimo del 100%. Se è stata eseguita una sola tranche rossa (25%), la conferma verde porta la posizione al 75%, non al 100%. Le tranche rosse non eseguite vengono annullate.

La posizione massima è il 100%. Non si aggiungono tranche rosse oltre il 50%.

## Uscite

Le uscite restano **sperimentali e non promosse**. La variante E del ledger master vende 50 punti percentuali al primo restringimento verde confermato soltanto se la posizione è almeno al 100%, una sola volta per fase verde; il cambio confermato al ROSSO chiude la posizione residua. Pendenza e velocità della nuvola sono diagnostiche e non modificano ancora l'uscita. Il confronto delle varianti A–E e l'holdout devono rimanere confrontabili con PredictorChatGPT.

## Regole di validazione per l'universo Factor

- Prima di ogni calcolo, verificare ISIN, ticker Yahoo, borsa, valuta, share class, TER, distribuzione/accumulazione e disponibilità di OHLC adjusted.
- Le righe del catalogo marcate "da verificare" non entrano in backtest o ranking.
- Requisito minimo di storia: 260 sedute valide; controlli su duplicati, lacune, prezzi non positivi e salti anomali.
- Nessun ticker o dato mancante può essere sostituito silenziosamente; registrare esclusioni e motivazioni.
- Applicare le stesse finestre temporali e gli stessi prezzi di esecuzione del master. Non confrontare risultati calcolati su date o universi differenti.
- Report separati per Equal Weight, Momentum, Value, Quality e High Dividend, oltre al totale; includere numero di ETF eleggibili/esclusi.
- Confrontare con Buy & Hold e con il modello a solo cambio colore. Riportare CAGR, rendimento totale, massimo drawdown, esposizione, turnover, operazioni completate, vincenti/perdenti e dispersione per ETF.
- Congelare l'holdout cronologico prima di leggere i risultati; nessun tuning ex post.
- Pubblicare prezzi/data aggiornamento, segnali teorici, ledger e motivi delle esclusioni. La tranche teorica non è una posizione reale.

## Criteri di promozione

Nessuna promozione a segnale operativo finché: (1) il catalogo Factor non è verificato; (2) il motore replica il master con test di parità; (3) il backtest storico e l'holdout cronologico sono completati; (4) il ledger prospettico è alimentato con run riusciti; (5) i risultati sono confrontati al netto di costi realistici. Il modello può risultare valido per alcuni fattori e non per altri: non si selezionano ex post solo gli ETF vincenti.

## Stato dell'integrazione

Questa specifica documenta il perimetro e le regole comuni. Non certifica ancora l'esistenza di un feed prezzi Factor aggiornato, di un backtest Factor eseguito o di un ledger popolato. Tali elementi devono essere verificati e implementati prima di pubblicare risultati o segnali.
