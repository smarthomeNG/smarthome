
.. index:: Admin GUI; Items
.. index:: Items; Admin GUI


=====
Items
=====

Unter **Items** können die eingelesenen Items und ihre Eigenschaften angezeigt und bearbeitet werden. Außerdem können die zur
Verfügung stehenden Itemstruktur-Templates angezeigt werden.


.. index:: Itemtree
.. index:: Items; Itemtree
.. index:: Items; Item Baum

Item Baum
=========

Hier kann die Baum-Struktur der geladenen Items angezeigt werden. Außerdem können die Eigenschaften und Attribute eines
ausgewählten Items angezeigt und bearbeitet werden.

.. note::

    Die Baum-Struktur zeigt die in SmartHomeNG geladenen Items an. Wenn während der Laufzeit von SmartHomeNG Änderungen
    **an den Item Definitionen in den Konfigurationsdateien** vorgenommen werden, so wird dieses hier bis zu einem Neustart
    von SmartHomeNG nicht sichtbar. Änderungen, die über die hier angebotenen Funktionen erfolgen, sind unmittelbar sichtbar.
    Neu hinzugekommene Items können ohne Neustart mit der Funktion :ref:`Neue Items von Platte übernehmen
    <admin_items_sync>` geladen werden.


.. image:: assets/items-itemtree.jpg
   :class: screenshot

Der Item Baum kann die Items mit dem vollen Pfad-Namen oder verkürzt nur mit dem Item Namen (wie im Screenshot oben)
anzeigen. Das gewünschte Verhalten kann unter System/Konfiguration im Tab Admin Modul eingestellt werden. Dort kann
auch eingestellt werden, ab wieviel eingegebenen Zeichen die Suche beginnen soll.

In den rechts angezeigten Item Informationen kann der Wert des Items live angepasst werden.


.. index:: Items; Item erstellen
.. index:: Items; Item bearbeiten
.. index:: Items; Item umbenennen
.. index:: Items; Item kopieren
.. index:: Items; Item löschen

Item erstellen, bearbeiten, umbenennen, kopieren und löschen
------------------------------------------------------------

Über das Aktionen-Menü in den Item Informationen (bzw. die Buttons oberhalb des Item Baums) können Items direkt
über die Admin-Oberfläche angelegt, bearbeitet, umbenannt/verschoben, kopiert und gelöscht werden.

Die Änderungen werden in die YAML Datei geschrieben, in der das Item definiert ist. Kommentare und Leerzeilen in
dieser Datei bleiben dabei erhalten. Ein Item, dessen Definition auf mehrere Dateien verteilt ist, wird in allen
betroffenen Dateien angepasst. Gecachte Werte (Attribut ``cache``) bleiben beim Umbenennen erhalten.

Es kann immer nur eine dieser Aktionen gleichzeitig ausgeführt werden. Läuft bereits eine Aktion (z.B. aus einem
zweiten Browser-Fenster), wird eine weitere abgelehnt und kann nach Abschluss der ersten erneut ausgelöst werden.

Item erstellen
~~~~~~~~~~~~~~~

Beim Anlegen eines neuen Items kann ein vollständiger, mehrstufiger Item-Pfad angegeben werden. Fehlende
übergeordnete Items werden dabei automatisch als leere Items angelegt.

.. image:: assets/items-item-create.jpg
   :class: screenshot

Item bearbeiten
~~~~~~~~~~~~~~~~

Der Bearbeiten-Dialog zeigt die vollständige Attribut-Konfiguration des Items zur Bearbeitung an. Beim
Speichern wird die komplette Konfiguration des Items ersetzt: Wird ein zuvor vorhandenes Attribut im Dialog
entfernt, ist es danach nicht mehr vorhanden.

.. image:: assets/items-item-edit.jpg
   :class: screenshot

Item umbenennen / verschieben
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Über den Umbenennen-Dialog kann einem Item ein neuer Name und/oder ein neues übergeordnetes Item zugewiesen
werden. Fehlt das gewünschte neue übergeordnete Item, wird vor der Ausführung nachgefragt, ob es (leer)
automatisch angelegt werden soll.

Referenzen auf das umbenannte Item (z.B. in ``trigger``, ``eval``, ``on_change``/``on_update``, ``cycle``,
``autotimer`` oder den ``hysteresis_upper_threshold``/``hysteresis_lower_threshold`` Attributen anderer Items)
werden dabei nach bestem Wissen automatisch angepasst. Da das nicht in jedem Fall zuverlässig möglich ist,
öffnet sich nach der Aktion automatisch ein Dialog mit nicht angepassten Referenzen, damit sie manuell
korrigiert werden können. Der Hinweis dazu bleibt sichtbar, bis der Dialog geschlossen wird.

.. image:: assets/items-item-rename.jpg
   :class: screenshot

Item kopieren
~~~~~~~~~~~~~

Über den Kopieren-Eintrag im Aktionen-Menü kann ein Item unter einem neuen Pfad dupliziert werden; das
Quell-Item bleibt dabei unverändert erhalten. Kopiert werden kann nur ein bereits gespeichertes Item (d.h.
ein Item, das in einer Konfigurationsdatei existiert). Mit dem Schalter **Unter-Items einschließen** wird
festgelegt, ob nur das Item selbst oder der gesamte Unterbaum mit kopiert wird. Fehlt das gewünschte neue
übergeordnete Item, wird - wie beim Umbenennen - vor der Ausführung nachgefragt, ob es automatisch angelegt
werden soll.

Referenzen des kopierten Items (z.B. ein ``eval``, das ein Unter-Item referenziert) werden nur dann
auf den neuen Pfad angepasst, wenn das referenzierte Item auch tatsächlich mit kopiert wurde. Zeigt eine
Referenz auf ein Item, das nicht Teil der Kopie ist - weil **Unter-Items einschließen** deaktiviert war, oder
weil die Referenz ohnehin außerhalb des kopierten Unterbaums liegt -, bleibt sie unverändert auf dem Original,
statt ins Leere zu zeigen. Relative Referenzen (siehe :doc:`Relative Item Referenzen
</referenz/items/attributes_relative_referenzen>`) werden grundsätzlich nicht umgeschrieben, da ihr Ziel von
der Position des Items abhängt; stattdessen wird geprüft, ob sie nach der Kopie noch auf das ursprünglich
gemeinte Ziel zeigen würden.

Referenzen, die weiterhin auf das Original zeigen, sowie relative Referenzen, die nach der Kopie eventuell
nicht mehr korrekt sind, werden - wie beim Umbenennen - nach der Aktion automatisch in einer Liste angezeigt,
damit sie manuell überprüft werden können.

Item löschen
~~~~~~~~~~~~

Besitzt ein zu löschendes Item Unter-Items, so wird vor dem Löschen die Anzahl der betroffenen Items im
gesamten Unterbaum angezeigt und eine explizite Bestätigung verlangt.

Referenziert ein anderes Item das zu löschende Item (z.B. über ``trigger``, ``eval``, ``on_change``/
``on_update``, ``cycle``, ``autotimer`` oder die ``hysteresis_upper_threshold``/``hysteresis_lower_threshold``
Attribute), werden diese Referenzen vor dem Löschen angezeigt. Eindeutig bereinigbare Referenzen (z.B.
``trigger``) werden automatisch angepasst; bei ``eval``/``on_change``/``on_update`` Ausdrücken, deren
Bereinigung den Ausdruck vollständig entfernen würde, wird der bisherige Ausdruckstext zur Prüfung angezeigt,
bevor er verloren geht.

.. image:: assets/items-item-delete.jpg
   :class: screenshot


.. _admin_items_sync:

.. index:: Items; Neue Items von Platte übernehmen
.. index:: Items; Sync

Neue Items von Platte übernehmen
--------------------------------

Wurden Items in den Item-Konfigurationsdateien ergänzt (z.B. mit dem Editor unter **Item Konfiguration** oder
direkt auf dem Server), können die **neuen** Items ohne Neustart von SmartHomeNG geladen werden. Der Button
**Neue Items von Platte übernehmen** befindet sich in der Werkzeugleiste oberhalb des Item Baums und auf der
Seite **Item Konfiguration**. Nach dem Anlegen oder Speichern einer Item-Konfigurationsdatei weist dort außerdem
ein Hinweis auf die Funktion hin; übernommen wird erst nach einer Bestätigung im Dialog.

Dazu liest SmartHomeNG alle Item-Dateien so ein wie beim Start und vergleicht das Ergebnis mit den geladenen Items.
Der Dialog zeigt vor dem Übernehmen, was passieren würde:

* **Neue Items:** Sie werden angelegt, wie nach einem Neustart: Plugins werden informiert, ``eval``-Ausdrücke
  werden initial ausgeführt, und bestehende Items oder Logiken, deren ``eval_trigger`` bzw. ``watch_item`` auf die
  neuen Items passt, werden mit ihnen verbunden. Die Items werden zusammen mit ihren Unter-Items angezeigt.
* **Geänderte Items** (Attribute, die sich gegenüber den geladenen Items unterscheiden) und **entfernte Items**
  werden nur angezeigt, aber nicht verändert. Dafür ist ein Neustart von SmartHomeNG erforderlich. Das gilt auch
  für Änderungen an Struktur Templates.

Die Funktion schreibt keine Dateien. Enthält eine Item-Datei Fehler (z.B. ungültiges YAML oder eine unbekannte
Struktur), werden die Fehler mit Dateinamen angezeigt, und das Übernehmen ist gesperrt, bis die Datei korrigiert
ist und der Dialog neu geladen wurde. Wurden die Dateien zwischen Anzeige und Übernehmen geändert, wird nichts
übernommen; der Dialog zeigt dann den aktuellen Stand. Kann ein Item nicht angelegt werden, wird es nach dem
Übernehmen als nicht angelegt aufgelistet (die Ursache steht im Log von SmartHomeNG); die übrigen neuen Items
bleiben angelegt. Wie bei den anderen Aktionen kann nur eine Aktion gleichzeitig laufen.

.. note::

    Plugins, die ihre Items nur beim Start der Plugin-Ausführung auswerten (z.B. für ein initiales Einlesen),
    tun das für nachträglich geladene Items nicht. In diesem Fall ist ein Neustart erforderlich.


Item Monitoring
---------------

Auf dem Tab **Überwachte Items** können die Item Werte und deren Veränderungen gemonitored werden. Dazu werden vorher
die Items im Item-Tree ausgewählt und mit dem Button **Überwachen** über den Items Details die Überwachung aktiviert
bzw. deaktiviert.

Diese Überwachung kann bei der Entwicklung von Logiken, eval-Ausdrücken oder User-Functions hilfreich sein, da die
Veränderung von Items, welche an völlig unterschiedlichen Stellen im Item-Tree definiert sind, übersichtlich in einer
Tabelle dargestellt wird.


.. image:: assets/items-item-monitoring.jpg
   :class: screenshot


|

Item Konfiguration
==================

Hier können Dateien zur Definition von Items bearbeitet werden. Auf der linken Seite können Item-Konfigurationsdateien
angelegt, gelöscht oder zur Bearbeitung ausgewählt werden.

.. image:: assets/items-configuration.jpg
   :class: screenshot

Eine Dialog-gestützte Bearbeitung einzelner Items steht über den Item Baum zur Verfügung (siehe oben). Diese Seite
dient weiterhin der direkten Bearbeitung ganzer Item-Konfigurationsdateien im YAML Format.

Neu hinzugefügte Items werden erst nach einem Neustart oder mit dem Button **Neue Items von Platte übernehmen**
geladen (siehe :ref:`Neue Items von Platte übernehmen <admin_items_sync>`).


Es können Item Struktur Templates angelegt werden, um sich wiederholende Strukturen einfacher zu verwalten. Item
Strukturen können in Plugins und individuell für die Installation von SmartHomeNG angelegt werden.


Struktur Templates
==================

Hier werden alle zur Verfügung stehenden Struktur Templates angezeigt. Das sind die Struktur Templates die von Plugins
definiert werden, die aktuell in SmartHomeNG konfiguriert sind und die im Verzeichnis ``etc/structs`` konfigurierten
Strukturen.
Strukturen aus Plugins sind daran zu erkennen, dass der Name der Item Struktur mit dem Namen des Plugins beginnt, an den
sich mit einem Punkt getrennt der eigentliche Name der Struktur anschließt.

.. image:: assets/items-structtemplates.jpg
   :class: screenshot


Struktur Konfiguration
======================

Hier können eigene Struktur Templates konfiguriert werden, die als yaml Dateien im Verzeichnis ``etc/structs``
gespeichert werden.

.. image:: assets/items-struct-configuration.jpg
   :class: screenshot


.. index:: Struktur Templates
.. index:: Items; Struktur Templates

