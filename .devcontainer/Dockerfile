FROM ubuntu:24.04

# Install build dependencies for Python and other tools
RUN apt-get update && \
    apt-get install -y \
    build-essential \
    wget \
    libssl-dev \
    zlib1g-dev \
    libncurses5-dev \
    libncursesw5-dev \
    libreadline-dev \
    libsqlite3-dev \
    libgdbm-dev \
    libdb5.3-dev \
    libbz2-dev \
    libexpat1-dev \
    liblzma-dev \
    tk-dev \
    git \
    curl \
    sudo \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Build and install Python 3.13.2
RUN wget https://www.python.org/ftp/python/3.13.2/Python-3.13.2.tgz && \
    tar xzf Python-3.13.2.tgz && \
    cd Python-3.13.2 && \
    ./configure --enable-optimizations && \
    make -j$(nproc) && \
    sudo make altinstall && \
    cd .. && \
    rm -rf Python-3.13.2 Python-3.13.2.tgz

# Create user vscode
RUN useradd -m vscode && echo "vscode ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers
USER vscode
WORKDIR /home/vscode

# Set up Python 3.13 as default and create virtual environment
RUN sudo ln -sf /usr/local/bin/python3.13 /usr/bin/python3 && \
    /usr/local/bin/python3.13 -m venv /home/vscode/venv && \
    . /home/vscode/venv/bin/activate && \
    pip install --upgrade pip

# Install Home Assistant dev branch in virtual environment
RUN . /home/vscode/venv/bin/activate && \
    pip install --no-cache-dir git+https://github.com/home-assistant/home-assistant.git@dev

# Add virtual environment activation to bash profile
RUN echo 'source /home/vscode/venv/bin/activate' >> /home/vscode/.bashrc

CMD ["bash"] 