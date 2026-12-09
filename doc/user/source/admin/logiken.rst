
.. index:: Admin GUI; Logiken
.. index:: Logiken; Admin GUI


=======
Logiken
=======

Liste der Logiken
=================

Unter **Logiken** wird eine Liste der konfigurierten Logiken mit einer Reihe von Informationen angezeigt.
Rechts in der jeweiligen Zeile sind Buttons, über die

- eine Logik ausgelöst (getriggert) werden kann,
- eine Logik neu geladen werden kann,
- eine Logik deaktiviert bzw. aktiviert werden kann,
- eine Logik entladen werden kann,
- eine Logik inclusive Code und Parametern gelöscht werden kann

Die Liste der geladenen Logiken ist nach dem Namen der Logik alphabetisch sortiert.

Nicht geladene Logiken werden am unteren Ende der Liste angezeigt. Für nicht geladene Logiken stehen
nur zwei Buttons zum Auslösen von Aktionen zur Verfügung, über die

- eine Logik geladen werden kann,
- eine Logik inclusive Code und Parametern gelöscht werden kann

Oberhalb der Liste findet sich ein Button, der die Erstellung einer neuen Logik ermöglicht.

Auf einem 2. Tab kann eine Liste der Systemlogiken eingesehen werden.

.. image:: assets/logics.jpg
   :class: screenshot



.. index:: Logiken; Editor

Logiken können in dieser Ansicht gruppiert werden. Wenn mindestens eine Logik einer Gruppe
zugeordnet wird, ändert sich die Ansicht von einer flachen Liste, in eine Liste aufklappbarer Gruppen.

.. index:: Logiken; Gruppen
.. index:: logic_groups.yaml

Die Gruppen werden auf der Seite **Logik Gruppen** verwaltet. Dort können Gruppen angelegt, mit Titel und
Beschreibung versehen, gelöscht oder in eine andere Gruppe eingegliedert werden; außerdem können Logiken einer Gruppe
zugeordnet oder aus ihr entfernt werden. Die Definitionen der Gruppen werden in der Datei ``etc/logic_groups.yaml``
gespeichert, die Zuordnung einer Logik zu ihren Gruppen im Parameter ``logic_groupname`` der Logik in der
``etc/logic.yaml``. Wird in der ``etc/logic.yaml`` eine Gruppe verwendet, die nicht definiert ist, zeigt die Liste der
Logiken einen Hinweis mit den betroffenen Gruppennamen an.

.. image:: assets/logics-grouped.jpg
   :class: screenshot


|

Logik Editor
============

Der Logik Editor ermöglicht es Logiken zu erstellen oder zu ändern, sowie die Parameter zu konfigurieren, welche
die Ausführung der Logik steuern. Der Logik Editor wird durch einen Klick auf den entsprechenden Dateinamen in
der Liste der Logiken oder durch den Button **Neue Logik** gestartet.


Code Editor
-----------

Das Tab mit dem Code Editor ermöglicht, den Python Code der Logik zu erfassen/zu ändern und die Logik zu aktivieren, zu deaktivieren oder neu zu laden.

.. image:: assets/logics-codeeditor.jpg
   :class: screenshot


Parameter Editor
----------------

Das Tab mit den Parametern ermöglicht die Konfiguration der Ausführung der Logik. Hier können verschiedene Trigger
für die Logik konfiguriert werden.

.. image:: assets/logics-parametereditor.jpg
   :class: screenshot

Beschreibung
~~~~~~~~~~~~

Hier kann eine Beschreibung der Logik angegeben werden, die dann in der Liste der Logiken angezeigt wird.


Gruppe(n)
~~~~~~~~~

Hier werden die Gruppen ausgewählt, denen die Logik angehört. Nach Eingabe der ersten Zeichen werden die
definierten Gruppen zur Auswahl angeboten.



Cycle
~~~~~

Hier kann angegeben werden, nach wieviel Sekunden die Logik getriggert werden soll.


Crontab
~~~~~~~

Wenn mehrere Einträge als Liste eingegeben werden sollen, so sind die Einträge durch ein | Zeichen zu trennen.


Runtime warning / Runtime cancel
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``runtime_warn``: Sekunden, die ein Lauf der Logik dauern darf, bevor eine Warnung in das Log der Logik geschrieben
wird (danach erneut bei jeder Verdopplung der Laufzeit). Bei leerem Feld gilt ``runtime_warn`` aus
``smarthome.yaml`` (Standard: 120), ``0`` schaltet die Warnung für diese Logik ab. Für Logiken, die absichtlich lange
laufen (z.B. mit ``time.sleep``), kann hier ein höherer Wert eingetragen werden.

``runtime_cancel``: Sekunden, nach denen ein Lauf automatisch abgebrochen wird. Bei leerem Feld wird nie automatisch
abgebrochen.

Während Lauf
~~~~~~~~~~~~

``on_overlap``: Was ein Trigger bewirkt, der eintrifft, während die Logik noch läuft: parallel ausführen
(``parallel``, Standard), Trigger verwerfen (``skip``) oder nach Ende des laufenden Laufs genau einmal erneut mit dem
zuletzt eingetroffenen Trigger ausführen (``rerun_last``).

Alle drei Parameter werden in ``logic.yaml`` gespeichert, siehe
:doc:`Standardparameter von Logiken </referenz/logiken/logiken_standardparameter>`. Sie gelten für die geladene Logik
nach dem Speichern mit Neuladen der Logik.


Watch Items
~~~~~~~~~~~

Eine Liste mit Vorschlägen zur Autovervollständigung wird nach Eingabe der ersten 3 Zeichen angezeigt.
Mit den Pfeiltasten kann in der Liste navigiert werden. Mit ENTER wird die Auswahl als Watch-Item hinzugefügt.


Plugin spezifische Parameter
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Falls ein geladenes Plugin einen Logik-Parameter definiert, so wird er in dieser Liste dargestellt und kann bei
Bedarf konfiguriert werden.
