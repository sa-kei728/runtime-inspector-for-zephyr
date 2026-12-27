// The command that starts Python. On Windows with Python only in WSL2: wsl -d Ubuntu-24.04 -- python3
export const [PYTHON, ...PYTHON_OPTIONS] = (process.env.ZRI_PYTHON ?? "python3").split(" ") as [string, ...string[]];
