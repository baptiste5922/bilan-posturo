# C6-T14 — Mises en échec

Jouées le 23 décembre 2026 sur des copies jetables (macOS, Python 3.14), sans et avec `-O`.
Témoin non muté : vert dans les deux modes.

| Mutation | Test rougi (deux modes) |
|---|---|
| U1 — second déclencheur retiré de `-Trigger` | `test_la_tache_du_serveur_est_relancee` |
| U2 — intervalle d'une heure | `test_la_tache_du_serveur_est_relancee` |
| U3 — `arreter_de_force` retiré de `basculer` | `test_un_serveur_relance_pendant_la_bascule_est_arrete_avant_de_repartir` |
| U4 — `arreter_de_force` avant la pose des fichiers | idem |
| U5 — `arreter_de_force` après `effacer_pycache` | idem |

Après l'audit (D8), quatre mutations vivent dans la suite et y rougissent à chaque passage
(`test_la_tache_est_desactivee_le_temps_de_l_arret`) : installateur ou désinstallateur sans
désactivation, tâche jamais réactivée, réactivée hors du `finally`.

Un premier passage était rouge partout, témoin compris : les copies n'étaient pas des dépôts Git, que
la fabrique de paquets d'essai exige. Résultat écarté, harnais corrigé, tout rejoué.
