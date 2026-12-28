# Precios de cartas

Tarea diaria que prepara los precios que muestra una app de aficionados, sin ánimo de lucro. Los archivos están en la rama `datos`.

- Cardmarket: guía de precios pública de [Cardmarket](https://www.cardmarket.com). No es su tendencia tal cual, sino una estimación propia más baja, hecha con la tendencia y las medias de 1, 7 y 30 días.
- TCGplayer (no tiene cartas chinas): a través de [TCGCSV](https://tcgcsv.com), en euros según el cambio del Banco Central Europeo.
- Historial en `h/` (Cardmarket) y `g/` (TCGplayer, desde 2024; lo anterior a esta tarea sale del archivo de TCGCSV, con `historial_tcg.py`): un valor por día (40 días), por semana (200 días) y por mes.
- CardTrader: anuncios de su [API oficial](https://www.cardtrader.com).

Los precios son orientativos y pertenecen a sus fuentes. Proyecto sin relación con Cardmarket, TCGplayer, Nintendo ni The Pokémon Company.
