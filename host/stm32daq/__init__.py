"""STM32-DAQ host application.

The package is split into a dependency-free core (protocol, client, session,
recorder, command interpreter, simulator) and an optional Qt front end in
``stm32daq.gui``. Importing the core never requires Qt.
"""

__version__ = "0.2.2"
