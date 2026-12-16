


=======================
Entwicklungsrichtlinien
=======================

Im folgenden werden Hilfen und Richtlinien beschrieben, die wichtig sind, wenn das zu erstellende Plugin in
das globale Repository von SmartHomeNG aufgenommen werden soll.

|

Nutzung von git und GitHub
==========================

Eine recht umfassende Einführung (in englischer Sprache) in git ist auf `gitimmersion.com <https://gitimmersion.com>`_
zu finden.

Wenn das Plugin veröffentlicht werden soll, ist es sinnvoll so schnell wie möglich ein
`Konto auf github.com <https://github.com/signup>`_ zu erstellen.

Falls die Kommandozeilenversion der Git-Software zu komplex erscheint, ist **SourceTree** von Atlassian eine gute
Client Software mit graphischer Oberfläche. Alternativ kann auch auf **GitHub Desktop** zurück gegriffen werden.
Beide Tools sind kostenlos erhältlich.

|

Die Repositories von SmartHomeNG
================================

Der Code von SmartHomeNG ist in zwei Repositories auf github.com gespeichert.

* **smarthomeNG/smarthome** enthält den Core von SmartHomeNG
* **smarthomeNG/plugins** enthält alle Plugins, die mit SmartHomeNG veröffentlicht werden.

Das Plugins-Repository wird als Unterverzeichnis ``plugins`` in das Core-Verzeichnis geklont.


Repositories und Branches
-------------------------

Jedes Repository enthält mindestens zwei Branches:

  * **master**: enthält den stabilen Code, also die Releases von SmartHomeNG
  * **develop**: ist der Branch in dem die Entwicklung stattfindet, in den also neue Features und Plugins
    gemerged werden

In die Repositories von smarthomeNG pushen nur Mitglieder des Core-Teams. Alle anderen Entwickler arbeiten in
einem eigenen Fork auf GitHub und reichen Änderungen als Pull Request gegen den Branch **develop** ein.

|

Arbeitskopie einrichten
-----------------------

#. Auf GitHub für `smarthomeNG/smarthome <https://github.com/smarthomeNG/smarthome>`_ und
   `smarthomeNG/plugins <https://github.com/smarthomeNG/plugins>`_ jeweils über den Button **Fork** einen eigenen
   Fork anlegen.

#. Die eigenen Forks klonen (``USER`` = eigener GitHub-Benutzername):

   .. code-block:: bash

       git clone git@github.com:USER/smarthome.git smarthome
       cd smarthome
       git clone git@github.com:USER/plugins.git plugins

   GitHub akzeptiert beim Zugriff über HTTPS keine Passwörter. Für die Anmeldung wird ein SSH-Schlüssel
   oder ein Personal Access Token benötigt; alternativ übernimmt das GitHub CLI (``gh auth login``,
   ``gh repo fork smarthomeNG/smarthome --clone``) die Anmeldung.

#. Die Repositories von smarthomeNG als zusätzliches Remote ``upstream`` eintragen:

   .. code-block:: bash

       git remote add upstream https://github.com/smarthomeNG/smarthome.git
       git -C plugins remote add upstream https://github.com/smarthomeNG/plugins.git

   ``origin`` ist damit der eigene Fork, ``upstream`` das Repository von smarthomeNG.


Änderungen einreichen
---------------------

#. Für jede Änderung einen eigenen Branch vom aktuellen ``develop`` von smarthomeNG anlegen
   (im Verzeichnis ``plugins`` für Plugin-Änderungen):

   .. code-block:: bash

       git fetch upstream
       git checkout -b myplugin upstream/develop

#. Dateien ändern, mit ``git add`` auswählen und mit einer aussagekräftigen Beschreibung committen (``git commit``).

#. Den Branch in den eigenen Fork pushen:

   .. code-block:: bash

       git push -u origin myplugin

#. Auf GitHub einen Pull Request erstellen: Basis ``smarthomeNG/plugins`` (bzw. ``smarthomeNG/smarthome``),
   Branch ``develop``; Vergleich: ``USER/plugins``, Branch ``myplugin``.

Mitglieder des Core-Teams prüfen den Pull Request und mergen ihn in das Repository. Weitere Commits auf demselben
Branch landen automatisch im offenen Pull Request.

Hat sich ``develop`` von smarthomeNG inzwischen weiterentwickelt, wird der Branch so aktualisiert:

.. code-block:: bash

    git fetch upstream
    git merge upstream/develop
    git push


Den eigenen Fork aktuell halten
-------------------------------

Der Branch ``develop`` im eigenen Fork wird nur aus ``upstream`` aktualisiert, nicht für eigene Änderungen genutzt:

.. code-block:: bash

    git checkout develop
    git pull --ff-only upstream develop
    git push origin develop


Signierte Commits
-----------------

Falls Commits für GitHub verifizierbar signiert werden sollen, muss die Signierung auf GitHub und lokal konfiguriert
sein, z.B. mit gpg:

.. code-block:: bash

    git config --global commit.gpgSign true
    git config --global user.signingkey xxxxxxxxxxxxxxxx


Nützliche Git-Befehle
---------------------

  * **Liste der Änderungen** seit dem Release mit dem Tag VERSIONTAG:
    ``git log --pretty=format:"%s" <VERSIONTAG>..upstream/develop``
  * **Commit rückgängig machen**: ``git revert <commit>`` erzeugt einen neuen Commit, der die Änderung zurücknimmt.
    Die bestehende Historie bleibt unverändert, der Befehl ist daher auch auf bereits gepushten Branches sicher.
  * **Commit** in den aktuellen Branch **kopieren**: ``git cherry-pick <commit>``

Folgen Sie dem `Commit Atom Feed <https://github.com/smarthomeNG/smarthome/commits/develop.atom>`_


Globale Einstellungen
---------------------

  * Nur den aktuellen Branch pushen (nicht alle): ``git config --global push.default current``
  * Benutzereinstellungen anpassen:

    * ``git config --global user.name "Ihr Name"``
    * ``git config --global user.email you@example.com``

|

Code Stil
=========

Der Code sollte `pep 8 <https://www.python.org/dev/peps/pep-0008/>`_ entsprechen.
(Es ist ok den Fehler „E501-Zeile zu lang“ zu ignorieren.)

|


Programmieren beginnen
======================

  * **Kopieren** Sie das Beispiel-Plugin-Verzeichnis: ``cp -r dev/sample_plugin plugins/myplugin``
  * **Bearbeiten** Sie die Hauptdatei: `vi plugins/myplugin/__init__.py`


Tools
-----

Nutzen Sie das folgende Tool, um Ihren Code zu testen:


ruff
~~~~

SmartHomeNG nutzt ``ruff`` für Linting und Formatierung.

   * ``pip3 install ruff``
   * Code prüfen: ``ruff check yourcode.py``
   * Code formatieren: ``ruff format yourcode.py``


Testen und Dokumentieren
------------------------

Bitte den Code des Plugins ausgiebig testen und dokumentieren!

In Ihrem Plugin-Verzeichnis sollte sich eine Datei ``user_doc.rst`` (aus dem Verzeichnis „sample_plugin“) befinden.
Bitte diese Datei mit den notwendigen Informationen befüllen. ``vi plugins/myplugin/user_doc.rst``

Methoden und Funktionen sollten mit einem Docstring versehen werden, der den Zweck der Methode/Funktion, die
Aufrufparameter und den Rückgabewert beschreibt.

Weiterhin ist es sinnvoll, **Unittests** für das Plugin zu erstellen.


Basic Rules
-----------

   * Nur Pull Requests gegen den **develop Branch** des jeweiligen Repositories stellen
   * Änderungen an Inhalten des smarthomeNG/smarthome-Repositorys müssen mit dem SmartHomeNG-Entwicklerteam
     (möglichst vor der Entwicklung) abgeklärt werden.
   * Änderungen an Plugins anderer Autoren/Maintainer müssen mit dem jeweiligen Autoren/Maintainer abgeklärt werden.
