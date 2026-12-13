pipeline {
    agent any
    stages {
        stage('Checkout') { steps { checkout scm } }
        stage('Install') { steps { sh 'python3 -m pip install -r requirements.txt pytest' } }
        stage('Test') { steps { sh 'python3 -m pytest -v' } }
        stage('Docker Build') { steps { sh 'docker build -t ai-expense-tracker:${BUILD_NUMBER} .' } }
    }
}
