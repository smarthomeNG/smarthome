
.. index:: Admin GUI; Plugins
.. index:: Plugins; Admin GUI


#######
Plugins
#######


Die Seite **Plugins** zeigt alle Plugins, die in ``etc/plugin.yaml`` konfiguriert sind, mit einer Zeile pro
Konfiguration (Instanz). Ein geladenes Plugin, dessen Konfiguration inzwischen gelöscht wurde, wird ebenfalls
aufgeführt. Der Zustand der Plugins wird alle 15 Sekunden aktualisiert. Die Liste ist nach dem Namen der Plugins sortiert; ein vorangestelltes ``priv_`` zählt dabei nicht.


=================
Liste der Plugins
=================

Das Symbol links in der Zeile zeigt, was das Plugin gerade tut:

- **grüner Punkt**: Das Plugin läuft.
- **Pause-Zeichen**: Das Plugin ist über sein ``pause_item`` angehalten.
- **rotes Quadrat**: Das Plugin ist geladen, aber gestoppt.
- **rotes Dreieck mit Ausrufezeichen**: Das Plugin konnte nicht geladen oder nicht gestartet werden. Die Ursache steht
  im Tooltip und im Dialog des Plugins.
- **grauer Ring**, Zeile schraffiert: Das Plugin ist nicht geladen.

Der Schalter **Autostart** legt fest, ob das Plugin beim nächsten Start von SmartHomeNG geladen und gestartet wird. Am
aktuellen Zustand des Plugins ändert er nichts. So kann ein Plugin außer Betrieb genommen werden, ohne seine
Konfiguration zu verlieren.

Ist neben dem Symbol ein Pfeil-Symbol zu sehen, haben sich der Code oder die Konfiguration des Plugins geändert, seit es
geladen wurde. Ein Klick darauf startet ein laufendes Plugin mit dem aktuellen Stand neu.

Außerdem zeigt die Zeile die Version des Plugins und, falls vorhanden, einen Link zu seinem Webinterface. Wurde ein geladenes
Plugin aktualisiert, stehen dort die laufende und die installierte Version, z.B. ``1.7.2 → 1.7.3``. Die neue Version läuft
nach dem Neustart des Plugins.

.. note::

   Webinterfaces von Plugins können die durch das Admin Interface genutzte Art der Authentifizierung noch nicht
   erkennen/nutzen. Deshalb erscheint beim ersten Aufruf eines Web Interfaces der Basic-Auth Anmeldedialog des Browsers
   und es muss eine Anmeldung mit Username/Passwort des Admin Interfaces erfolgen.


.. index:: Plugins; Aktionen
.. index:: Admin GUI; Plugin Aktionen
.. index:: Plugins; Laden, Entladen, Neu laden
.. index:: Admin GUI; Plugin laden

Plugins starten und stoppen
===========================

Rechts in jeder Zeile kann ein laufendes Plugin gestoppt und jedes andere gestartet werden. **Start** verwendet immer
den aktuellen Code und die aktuelle Konfiguration. Ein nicht geladenes Plugin wird dazu geladen, bei einem über sein
``pause_item`` angehaltenen Plugin wird das Item auf ``False`` gesetzt.

Alle Instanzen eines Plugins verwenden denselben Code. Hat er sich geändert, werden deshalb auch die anderen laufenden
Instanzen neu gestartet. In diesem Fall erfolgt vorher eine Rückfrage.

Das Menü am Ende der Zeile enthält weitere Aktionen:

- **Bearbeiten**: Öffnet den Dialog des Plugins.
- **Code neu laden**: Liest den Code des Plugins neu ein und lädt alle geladenen Instanzen neu.
- **Entladen**: Entfernt das Plugin bis zum nächsten Start aus dem Speicher, ohne die Konfiguration zu verändern.
- **Plugin-Dokumentation öffnen**: Nur bei geladenen Plugins mit eigener Dokumentation.
- **Konfiguration löschen**: Entfernt die Konfiguration aus ``etc/plugin.yaml``.


.. index:: Plugin Konfiguration

====================
Plugin Konfiguration
====================

Ein Klick auf eine Zeile öffnet den Dialog des Plugins. Auf dem Smartphone öffnet sich zuerst die Seite des
Plugins, der Dialog dann über **Konfig & Info**. Der Tab **Konfiguration** enthält die Parameter, der Tab **Info**
Links zu Dokumentation, Support und Blog, die Metadaten, die Item-Attribute und die Items, die Updates des Plugins
auslösen.

Default Werte werden in grau angezeigt. Um zu den Standardwerten zurückzukehren, muss nur der Feldinhalt gelöscht werden,
bzw. bei Auswahl Listen der Wert über das **x** neben dem Wert gelöscht werden.

.. image:: assets/plugin-config.jpg
   :class: screenshot

**Sichern** speichert die Konfiguration. Ein laufendes Plugin verwendet sie erst, wenn es neu gestartet wird; bis dahin
wird an den betroffenen Parametern der aktive Wert angezeigt. **Sichern & neu starten** übernimmt die Änderungen sofort.

Über **Plugin hinzufügen** wird ein weiteres installiertes Plugin konfiguriert.
