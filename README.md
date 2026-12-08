# Kubeš Reality: nové nemovitosti (RSS pro Ecomail)

Každé ráno projde nabídku na https://kubesreality.cz/nemovitosti/, nově přidané nemovitosti zapíše do `state.json`
a z těch, které přibyly od minulého rána, udělá jednu položku v `docs/feed.xml`.

Feed: https://martin-vejmola.github.io/kubes-nove-nemovitosti-feed/feed.xml

Ecomail (účet realityjankubes) feed načítá v Další → RSS feedy. Automatizace s triggerem RSS feed se kontroluje každý den v 9:00
a e-mail kupujícím (štítek `optin_nakup`) pošle jen tehdy, když ve feedu najde novou položku. Když nic nepřibude, nic neodejde.

Položky vznikají, až když je ve `state.json` `"batching": true` (zapíná se se spuštěním automatizace). První položka po zapnutí
obsahuje všechny nemovitosti přidané od 1. 11. 2026.

Ruční spuštění: záložka Actions → Feed novych nemovitosti → Run workflow (volba „davka“ vytvoří položku hned).
