"""
Test Telegram Bot Connectivity
This script helps verify that your Telegram bot token and chat ID are configured correctly.
"""

import json
import sys
import requests


def load_config():
    """Load configuration from config.json"""
    try:
        with open('config.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print("❌ Error: config.json not found!")
        print("   Please copy config.example.json to config.json and add your credentials")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ Error: Invalid JSON in config.json: {e}")
        sys.exit(1)


def test_bot(bot_token, chat_id):
    """Test Telegram bot connectivity"""
    print("🤖 Testing Telegram Bot Configuration...\n")

    # Test 1: Check if bot token is valid
    print("1. Validating bot token...")
    url = f"https://api.telegram.org/bot{bot_token}/getMe"

    try:
        response = requests.get(url, timeout=10)
        data = response.json()

        if data.get('ok'):
            bot_info = data.get('result', {})
            print(f"   ✅ Bot token is valid!")
            print(f"   Bot name: {bot_info.get('first_name')}")
            print(f"   Bot username: @{bot_info.get('username')}")
        else:
            print(f"   ❌ Invalid bot token: {data.get('description')}")
            return False
    except requests.RequestException as e:
        print(f"   ❌ Network error: {e}")
        return False

    print()

    # Test 2: Send test message
    print("2. Sending test message...")
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    # test_message = (
    #     "🤖 *Telegram Bot Test Successful!*\n\n"
    #     "✅ Bot token: Valid\n"
    #     "✅ Chat ID: Configured\n"
    #     "✅ Connection: Working\n\n"
    #     "Your notification system is ready to use!"
    # )
    # Mock a real track inventory message in Spanish

    test_message = (
        "⚠️ ALERTA: Producto agotado\n\n"
        "📦 Producto: BALERO NISSAN\n"
        "🔑 Clave: TRA-200245\n"
        "🏷️ Categoría: BALERO IZQUIERDO\n"
        "🏢 Marca: TRACKONE\n\n"
        "⏰ Fecha y hora: 2025-12-27 14:30:00\n"
    )

    data = {
        "chat_id": chat_id,
        "text": test_message,
        "parse_mode": "Markdown"
    }

    try:
        response = requests.post(url, json=data, timeout=10)
        result = response.json()

        if result.get('ok'):
            print(f"   ✅ Test message sent successfully!")
            print(f"   Message ID: {result.get('result', {}).get('message_id')}")
            print("\n✅ All tests passed! Your Telegram bot is configured correctly.")
            return True
        else:
            error_desc = result.get('description', 'Unknown error')
            print(f"   ❌ Failed to send message: {error_desc}")

            if "chat not found" in error_desc.lower():
                print("\n💡 Tip: Make sure you've started a conversation with your bot first.")
                print("   1. Open Telegram and search for your bot by username")
                print("   2. Send any message to start the conversation")
                print("   3. Run this test again")

            return False
    except requests.RequestException as e:
        print(f"   ❌ Network error: {e}")
        return False


def main():
    print("=" * 60)
    print("  Telegram Bot Configuration Test")
    print("=" * 60)
    print()

    config = load_config()

    bot_token = config.get('telegram', {}).get('bot_token', '')
    chat_id = config.get('telegram', {}).get('chat_id', '')

    # Check if credentials are configured
    if not bot_token or 'EXAMPLE' in bot_token:
        print("❌ Error: Bot token not configured in config.json")
        print("   Please add your actual bot token from @BotFather")
        sys.exit(1)

    if not chat_id or chat_id == "123456789":
        print("❌ Error: Chat ID not configured in config.json")
        print("   Please add your actual Telegram chat ID")
        sys.exit(1)

    # Run tests
    success = test_bot(bot_token, chat_id)

    print()
    print("=" * 60)

    if success:
        print("✅ Configuration test completed successfully!")
        print("\nNext steps:")
        print("  1. Run 'install_dependencies.bat' to install required packages")
        print("  2. Run 'run_service.bat' to start the notification service")
    else:
        print("❌ Configuration test failed. Please fix the errors above.")

    print("=" * 60)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
