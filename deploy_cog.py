import os
import subprocess
import sys

def main():
    if len(sys.argv) < 2:
        print("Usage: python deploy_cog.py <cog_name>")
        sys.exit(1)

    cog_name = sys.argv[1]
    cog_path = os.path.abspath("cogs")
    instance_name = "dev-instance"

    print(f"Deploying cog '{cog_name}' to Red instance '{instance_name}'...")
    
    # In Red, 'deploying' typically means ensuring the bot is running and then using [p]load.
    # We can provide a reminder and instructions.
    
    print("\nStep 1: Ensure your bot is running.")
    print(f"   Run: conda run -n red-env redbot {instance_name}")
    print(f"   (If you get an error that conda is not initialized, try: source /usr/etc/profile.d/conda.sh before running)")
    
    print("\nStep 2: Add your cogs path (if not already added).")
    print(f"   In Discord, type: [p]paths add {cog_path}")
    
    print("\nStep 3: Load the cog.")
    print(f"   In Discord, type: [p]load {cog_name}")
    
    print("\nTips:")
    print(f"   - To reload: [p]reload {cog_name}")
    print(f"   - To check loaded cogs: [p]cogs")

if __name__ == "__main__":
    main()
