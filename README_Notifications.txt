Telegram Notification Service - POS Tio Adan
============================================

REQUISITOS:
- Windows 7 o superior
- No se requiere Python instalado
- Conexion a Internet
- Bot de Telegram configurado

INSTALACION:

1. Copie estos archivos a la carpeta donde esta pos_inventory.db:
   - TelegramNotifications.exe
   - config.json (crear desde config.example.json)

2. Configure config.json:
   - Abra config.example.json
   - Reemplace YOUR_BOT_TOKEN con su token de @BotFather
   - Reemplace YOUR_CHAT_ID con su ID de chat
   - Guarde como config.json

3. Ejecute TelegramNotifications.exe
   - Se abrira una ventana de consola
   - Debe ver: "Starting notification service..."
   - Deje la ventana abierta para monitoreo continuo

USO:

- El servicio revisa la base de datos cada 5 minutos
- Envia notificaciones cuando productos llegan a 0 stock
- No envia notificaciones duplicadas para el mismo producto
- Presione Ctrl+C para detener el servicio

ARCHIVOS CREADOS:

- notification_state.db: Rastrea notificaciones enviadas
- logs/: Carpeta con registros del servicio

SOLUCION DE PROBLEMAS:

"config.json not found":
  → Cree config.json desde config.example.json

"Invalid bot token":
  → Verifique el token en config.json
  → Obtenga uno nuevo de @BotFather si es necesario

"Chat not found":
  → Inicie conversacion con su bot en Telegram primero
  → Verifique que el chat_id sea correcto

"Database not found":
  → Coloque el .exe en la misma carpeta que pos_inventory.db
  → O copie pos_inventory.db a la carpeta del .exe

NOTAS:

- La computadora debe estar encendida para monitoreo continuo
- Requiere conexion a Internet para enviar notificaciones
- El servicio se detiene al cerrar la ventana de consola
- Para ejecutar al inicio de Windows, agregue acceso directo a:
  shell:startup (Win+R, escribir shell:startup)

EJEMPLO DE CONFIGURACION:

Crear config.json con este contenido:

{
  "telegram": {
    "bot_token": "123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
    "chat_id": "987654321"
  },
  "check_interval_minutes": 5
}

PASOS PARA CREAR BOT DE TELEGRAM:

1. Busque @BotFather en Telegram
2. Envie /newbot
3. Siga las instrucciones
4. Copie el token que le da BotFather
5. Pegue el token en config.json

PASOS PARA OBTENER CHAT_ID:

1. Busque @userinfobot en Telegram
2. Inicie conversacion con el bot
3. El bot le mostrara su chat_id
4. Copie el chat_id a config.json

ESTRUCTURA DE ARCHIVOS:

pos_inventory.db           <- Base de datos del POS (requerido)
TelegramNotifications.exe  <- Servicio de notificaciones
config.json                <- Configuracion (requerido)
notification_state.db      <- Estado (auto-creado)
logs/                      <- Registros (auto-creado)

SOPORTE:

Para soporte tecnico o reportar problemas:
- Revise los archivos de log en la carpeta logs/
- Verifique que config.json este correctamente configurado
- Asegurese de tener conexion a Internet
- Pruebe con test_telegram.py primero (requiere Python)
