
=======
Plugins
=======

Das Grundsystem von SmartHomeNG kann durch den Einsatz von Plugins erweitert werden. Ein Plugin
ist ein Zusatzmodul in einem Unterverzeichnis unterhalb des Verzeichnisses ``plugins``.
Um ein Plugin in SmartHomeNG zu verwenden (eine Instanz des Plugins zu laden) muss eine Sektion
für das gewünschte Plugin in der Datei ``etc/plugin.yaml`` erstellt werden.

Für das oft benutzte KNX-Plugin sieht das z.B. so aus:

.. code:: yaml

   # etc/plugin.yaml
   knx:
       plugin_name: knx
   #    instance: knx_1
   #    host: 127.0.0.1
   #    port: 6720
   #    webif_pagelength: 0
       send_time: 600    # update date/time every 600 seconds, default none
       time_ga: 8/0/0
       date_ga: 8/0/1


Dabei kann der Name der **Plugin-Instanz** (Name des Abschnitts) frei gewählt werden. Es muss
nur darauf geachtet werden, dass er eindeutig ist, also nur einmal vorkommt. Der Name der Instanz
sollte auch so gewählt werden, dass es zu keiner Namensgleichheit mit Top-Level Items kommt.

Es gibt folgende allgemeine Parameter im Abschnitt eines Plugins:

+------------------+-------------------------------------------------------------------------------------+
| Parameter        | Bedeutung                                                                           |
+==================+=====================================================================================+
| plugin_name      | Der Kurzname des Plugins, das eingebunden werden soll (Name des Verzeichnisses      |
|                  | im ``../plugins`` Verzeichnis).                                                     |
|                  |                                                                                     |
|                  | **WICHTIG**: Bitte darauf achten, dass der Plugin Name Case-sensitive ist und der   |
|                  | Schreibweise des Verzeichnisnamens des Plugin entsprechen muss.                     |
+------------------+-------------------------------------------------------------------------------------+
| plugin_enabled   | Optional: Wenn dieser Parameter auf **False** gesetzt wird, wird das Plugin nicht   |
|                  | geladen, die Konfiguration bleibt jedoch erhalten und die Verwendung von Item-      |
|                  | Attributen dieses Plugins in den Itemkonfigurationen erzeugt keine Warnungen im Log.|
+------------------+-------------------------------------------------------------------------------------+
| plugin_version   | Optional: Wenn im Plugin Repository mehrere Versionen eines Plugins zur Verfügung   |
|                  | stehen, kann über diesen Parameter eine andere als die neueste Version des Plugins  |
|                  | geladen werden. Dazu muss die Versionsnummer des Plugins angegeben werden.          |
|                  | (z.B.  **plugin_version: 1.4.9**)                                                   |
+------------------+-------------------------------------------------------------------------------------+
| instance         | Optional: Nur der Wert **default** wird ausgewertet. Er legt fest, dass diese       |
|                  | Instanz den leeren Instanzbezeichner erhält (für Item-Attribute ohne                |
|                  | Instanzangabe).                                                                     |
+------------------+-------------------------------------------------------------------------------------+
| default_instance | Optional: Legt fest, welche Instanz von mehreren den leeren Instanzbezeichner       |
|                  | erhält (für Item-Attribute ohne Instanzangabe): **default_instance: true**.         |
|                  | **default_instance: false** wirkt wie ein fehlender Parameter.                      |
+------------------+-------------------------------------------------------------------------------------+
| webif_pagelength | Optional: Anzahl an Tabellenreihen, die im Plugin Webinterface standardmäßig        |
|                  | pro Seite angezeigt werden sollen. Bei **-1** werden alle Einträge auf einer Seite  |
|                  | gezeigt, bei **0** so viele, dass sie genau auf die Seite ohne Scrolling passen.    |
|                  | Weitere mögliche Werte sind 25, 50, 100. Der hier angegebene Wert überschreibt den  |
|                  | für das **http Modul** im ``/etc/module.yaml`` File über den gleichnamigen Parameter|
|                  | definierten globalen Wert.                                                          |
+------------------+-------------------------------------------------------------------------------------+


.. note::

    Wird dasselbe Plugin mehrfach eingebunden, ist der Name des jeweiligen Abschnitts in der ``plugin.yaml``
    der Instanzbezeichner. Item-Attribute werden dann um diesen Bezeichner ergänzt, also z.B.
    **avm_data_type@<abschnittsname>: uptime**. Mit **legacy_instances: true** in der ``etc/smarthome.yaml``
    gilt wieder das bis SmartHomeNG 1.12 übliche Verfahren, bei dem der Instanzname aus dem Parameter
    **instance** gelesen wird.


Die weiteren Einträge sind Plugin spezifisch. Welche Parameter ein Plugin kennt ist auch der
plugin.yaml Datei bzw. Doku des Plugins zu entnehmen. Je nach Plugin können sie verpflichtend oder
optional sein. Im obigen Beispiel sind sie alle (außer plugin_name) optional. Diese Parameter werden
beim Start von SmartHomeNG an das Plugin übergeben.

Ein **#** wirkt wie auch bei den Konfigurationsdateien der Items als Beginn eines Kommentars.



Multi-Instance Fähigkeit
========================

Es gibt Plugins, die so geschrieben sind, dass von ihnen mehrere Instanzen parallel geladen werden
können.

Wenn von solchen Plugins nur eine Instanz konfiguriert wird, ist nichts besonderes zu
beachten. Dann wird ein solches Plugin konfiguriert wie alle andern Plugins auch.

Wenn mehrere Instanzen eines Plugins konfiguriert werden, muss in der Konfiguration der Items
eine Information hinterlegt werden, auf welche Instanz des Plugins sich das Item bezieht. Dazu
**muss** jeder Instanz ein eindeutiger Name gegeben werden. Das ist der Name des Abschnitts in der
``etc/plugin.yaml``:

.. code:: yaml

   fb6360:
       plugin_name: avm
       ...

   fb7490:
       plugin_name: avm
       ...


Außerdem muss jedem Item die Information mitgegeben werden, auf welche Instanz sich das Item bezieht:

.. code:: yaml

   wan:
       connection_status:
           type: str
           avm_data_type@fb7490: wan_connection_status

Items ohne Instanzangabe gehören zu der Instanz, die den leeren Instanzbezeichner hat. Welche das ist,
wird mit dem Parameter **default_instance** (oder **instance: default**) festgelegt.

- Ist nur ein Abschnitt für das Plugin konfiguriert, ist er auch ohne Parameter die Standard-Instanz.
- Mit ``plugin_enabled: false`` abgeschaltete Abschnitte zählen mit. Wird ein Abschnitt ab- oder eingeschaltet, behalten
  die anderen Abschnitte ihren Instanzbezeichner und übernehmen keine Items. Auskommentierte oder gelöschte Abschnitte
  zählen nicht.
- Gibt es mehrere Abschnitte und ist keiner als Standard-Instanz festgelegt, nutzt keine Instanz die Attribute ohne
  Instanzangabe. Wird zu einem einzelnen Abschnitt ein zweiter hinzugefügt, sollte der erste deshalb
  ``default_instance: true`` erhalten. Eine Warnung im Log nennt die betroffenen Items.


Wenn ein Item mehrere Attribute nutzt, die das Plugin zur Verfügung stellt, ist als Grundregel
jedes Attribut mit der **@<instance>** zu ergänzen.

Es kann sein, dass die Ergänzung eines einzelnen Attributes reicht. Das ist dann in der Doku
des jeweiligen Plugins beschrieben.

Statt jedes Attribut zu ergänzen, kann im Item das Attribut **instance** mit dem Namen des Abschnitts angegeben
werden. Es gilt für das Item und alle darunter liegenden Items, solange sie kein eigenes **instance** setzen:

.. code:: yaml

   wan:
       instance: fb7490
       connection_status:
           type: str
           avm_data_type: wan_connection_status    # gilt als avm_data_type@fb7490

- ``instance: fb7490`` wirkt wie ``@fb7490`` an allen Attributen des Plugins, zu dem der Abschnitt ``fb7490`` gehört.
  Diese Attribute gehören dann zu der genannten Instanz und nicht mehr zur Standard-Instanz.
  Das gilt auch, wenn die genannte Instanz mit ``plugin_enabled: false`` abgeschaltet ist: Ihre Items bleiben dann ohne
  Plugin, bis sie wieder geladen wird.
- Mit ``instance: default`` wird wieder die Standard-Instanz verwendet, ebenso mit ``@default`` an einem Attribut.
- Items, die Attribute mehrerer Plugins mit benannten Instanzen nutzen, geben eine Liste an:
  ``instance: [fb7490, broker1]``. Jedes Plugin nutzt den Eintrag, der zu einem seiner Abschnitte passt.
  Plugins, zu denen kein Eintrag passt, ändern ihr Verhalten nicht, wenn alle Einträge Abschnitte anderer Plugins sind.
  Mit ``instance: [default, fb7490]`` nutzen die Standard-Instanz und ``fb7490`` dasselbe Attribut.
- Ein Attribut mit ``@<abschnittsname>`` hat immer Vorrang, auch wenn der Abschnitt die Standard-Instanz ist. Danach folgt
  das Attribut ohne ``@``, zuletzt ``@*``.
- Groß- und Kleinschreibung der Abschnittsnamen spielt in Items keine Rolle. Abschnitte, deren Namen sich nur darin
  unterscheiden, werden im Log als Fehler gemeldet und nur in der genauen Schreibweise gefunden.
- Nennt ``instance`` einen Namen, der kein Abschnitt der ``plugin.yaml`` ist, kann SmartHomeNG ihn keinem Plugin
  zuordnen. Die Standard-Instanzen **aller** Plugins lassen die Attribute ohne ``@`` dieses Items dann aus. Ein Fehler im
  Log nennt die betroffenen Items, Attribute und Plugins.
- SmartHomeNG merkt sich in ``var/plugin_sections.yaml``, zu welchem Plugin ein Abschnitt gehört. Wird ein Abschnitt
  auskommentiert oder gelöscht, sind deshalb nur die Attribute dieses Plugins betroffen, und das Log enthält eine
  Warnung. Mit ``plugin_enabled: false`` lässt sich ein Abschnitt ohne diese Warnung abschalten.
- Mit ``legacy_instances: true`` wird ``instance`` nur beim Einsetzen von structs ausgewertet.
- Die Referenz steht unter :doc:`instance </referenz/items/standard_attribute/instance>`.



Liste der verfügbaren Plugins
=============================

Details zu den :doc:`existierenden Plugins <../../plugins_all>` finden sich :doc:`hier <../../plugins_all>` .
