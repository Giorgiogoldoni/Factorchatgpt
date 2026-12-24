# FactorChatGPT

Laboratorio indipendente per analisi quantitative di ETF factor UCITS.

## Perimetro
- Equal Weight
- Momentum
- Value
- Quality
- High Dividend

## Moduli previsti
- Catalogo ETF e controllo delle quotazioni/listing
- Momentum e classificazione per fattore
- Kamal5
- KAMA Cloud e contrazione della nuvola
- Strategia ibrida e confronto con Buy & Hold
- Backtest con costi, gestione del cash e test out-of-sample

## KAMA CLOUD ELASTIC 2.0

**[Apri il protocollo FactorChatGPT](docs/KAMA_CLOUD_ELASTIC_2_0.md)**

L'implementazione Factor segue il protocollo master di [PredictorChatGPT](https://github.com/Giorgiogoldoni/PREDICTORCHATGPT/blob/main/docs/KAMA_CLOUD_ELASTIC_2_0.md), variante `two_25`. Il modello è separato da Kamal5, momentum e dagli altri moduli esistenti; non genera segnali operativi finché catalogo, dati, parità del motore, backtest e holdout non sono stati verificati. Il catalogo attuale contiene righe "da verificare": tali strumenti sono esclusi da qualsiasi risultato finché non vengono validati.

## Stato

Prima struttura pubblicata. Il catalogo è una base di lavoro e contiene righe con stato "da verificare": ISIN, ticker, share class, TER, distribuzione e disponibilità di serie storiche vanno validati prima di usare i dati per segnali o backtest.

Nessun rendimento o segnale operativo viene dichiarato in questa versione.
