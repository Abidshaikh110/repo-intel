# \# Repo Intel 2.1

# 

# \### AI-Powered GitHub Repository Intelligence Workspace

# 

# Repo Intel is an AI-powered developer workspace built with \*\*Python, Streamlit, GitHub REST API, and Groq\*\*. It helps developers understand unfamiliar codebases, explore source files, identify potential code issues, visualize repository structure, and generate technical documentation.

# 

# \---

# 

# \## Features

# 

# \- \*\*GitHub Integration\*\* — Analyze public GitHub repositories.

# \- \*\*ZIP Upload\*\* — Upload a local repository as a ZIP archive.

# \- \*\*AI Repository Analysis\*\* — Generate summaries and insights about source files.

# \- \*\*Architecture Explorer\*\* — Explore the repository's directory structure.

# \- \*\*File Explorer\*\* — Browse source files, preview code, and ask file-specific questions.

# \- \*\*AI Code Review\*\* — Identify potential bugs and code-quality concerns.

# \- \*\*Ask AI\*\* — Chat with an AI assistant about the analyzed repository.

# \- \*\*Documentation Generator\*\* — Generate project documentation.

# \- \*\*Export Options\*\* — Export results in CSV, JSON, and Markdown formats.

# \- \*\*Caching\*\* — Reduce repeated AI requests and improve efficiency.

# \- \*\*Light and Dark Modes\*\* — Choose your preferred interface appearance.

# 

# \## Technology Stack

# 

# | Technology | Purpose |

# |---|---|

# | Python | Core application |

# | Streamlit | Interactive web interface |

# | Groq | AI-powered analysis |

# | LangChain | LLM integration |

# | GitHub REST API | Repository access |

# | Pandas | Data processing and exports |

# 

# \## Project Structure

# 

# ```text

# repo-intel/

# │

# ├── app.py

# ├── main.py

# ├── requirements.txt

# ├── README.md

# ├── .env.example

# │

# ├── .streamlit/

# │   └── config.toml

# │

# ├── repo\_intel/

# │   ├── \_\_init\_\_.py

# │   ├── analyzer.py

# │   ├── config.py

# │   ├── github\_client.py

# │   └── models.py

# │

# └── tests/

# &#x20;   ├── test\_github\_client.py

# &#x20;   └── test\_models.py

# ```

# 

# \## Installation

# 

# \### 1. Clone the repository

# 

# ```bash

# git clone https://github.com/Abidshaikh110/repo-intel.git

# cd repo-intel

# ```

# 

# \### 2. Create a virtual environment

# 

# \*\*Windows PowerShell:\*\*

# 

# ```powershell

# py -m venv .venv

# .\\.venv\\Scripts\\Activate.ps1

# ```

# 

# \### 3. Install dependencies

# 

# ```bash

# python -m pip install --upgrade pip

# pip install -r requirements.txt

# ```

# 

# \### 4. Configure environment variables

# 

# Create your environment file:

# 

# ```powershell

# Copy-Item .env.example .env

# notepad .env

# ```

# 

# Add your Groq API key:

# 

# ```env

# GROQ\_API\_KEY=your\_groq\_api\_key

# GROQ\_MODEL=openai/gpt-oss-20b

# GITHUB\_TOKEN=

# ```

# 

# A GitHub token is optional and can help with API rate limits.

# 

# \*\*Important:\*\* Keep your `.env` file private. Never upload API keys or other secrets to GitHub.

# 

# \## Run the Application

# 

# Start the Streamlit application:

# 

# ```bash

# streamlit run app.py

# ```

# 

# Open the local URL displayed in your terminal, usually:

# 

# ```text

# http://localhost:8501

# ```

# 

# \## Usage

# 

# 1\. Open Repo Intel in your browser.

# 2\. Connect a public GitHub repository or upload a repository ZIP.

# 3\. Choose the maximum number of files to analyze.

# 4\. Start repository analysis.

# 5\. Explore the Overview, Files, Architecture, and Code Review pages.

# 6\. Ask questions through the Ask AI workspace.

# 7\. Generate and export documentation.

# 

# \## Run Tests

# 

# Execute the test suite:

# 

# ```bash

# python -m pytest -q

# ```

# 

# \## Command-Line Usage

# 

# Repo Intel also includes a command-line entry point:

# 

# ```bash

# python main.py psf/requests --max-files 8

# ```

# 

# \## Important Notes

# 

# \- AI-generated findings are suggestions, not proof of defects. Review them manually.

# \- The architecture visualization is inferred from directory structure; it is not a verified runtime dependency graph.

# \- Groq usage is subject to API rate limits and account restrictions.

# \- GitHub API rate limits may affect repository access.

# \- ZIP uploads and supported source-file processing have separate size limits.

# 

# \## Future Improvements

# 

# \- More advanced dependency analysis.

# \- Improved code-quality metrics.

# \- Additional export formats.

# \- More detailed repository insights.

# \- Deployment as a publicly accessible web application.

# 

# \## Author

# 

# \*\*Abid Ali\*\*

# 

# Software Engineering | Python | AI \& Machine Learning

# 

# GitHub: \[@Abidshaikh110](https://github.com/Abidshaikh110)

# 

# \---

# 

# \*Built to make understanding and exploring software repositories easier with AI.\*



