# Kubeš Reality: nové nemovitosti (RSS pro Ecomail)

Jednou denně projde nabídku na https://kubesreality.cz/nemovitosti/ a zapíše nově přidané nemovitosti do `state.json`.
Každé druhé pondělí (od 14. 12. 2026) vznikne v `docs/feed.xml` jedna položka se souhrnem nemovitostí přidaných za posledních 14 dní.

Feed: https://martin-vejmola.github.io/kubes-nove-nemovitosti-feed/feed.xml

Ecomail (účet realityjankubes) feed načítá v Další → RSS feedy. Automatizace s triggerem RSS feed se kontroluje každé úterý v 10:00
a e-mail kupujícím (štítek `optin_nakup`) odešle jen tehdy, když ve feedu najde nový souhrn. Když za 14 dní nic nepřibude, nic neodejde.

Ruční spuštění: záložka Actions → Feed novych nemovitosti → Run workflow.
