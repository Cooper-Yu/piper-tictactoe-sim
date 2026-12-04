pipeline {
    agent none
    options {
        disableConcurrentBuilds()
        timeout(time: 40, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
    }
    parameters {
        string(name: 'SOURCE_BUILD', defaultValue: '13', description: 'Successful piper-agent-check build to publish')
        choice(name: 'COMPONENT', choices: ['application', 'simulation'], description: 'Publish one tested component; existing tags are preserved')
    }
    stages {
        stage('Validate and pin tested image') {
            agent { label 'piper-wsl22' }
            steps {
                withEnv(["PIPER_SOURCE_BUILD=${params.SOURCE_BUILD}", "PIPER_COMPONENT=${params.COMPONENT}"]) {
                    sh '''
                        set -eu
                        python3 /home/cooper/piper-tictactoe-ci/tools/release_image.py prepare \
                          --build "$PIPER_SOURCE_BUILD" --component "$PIPER_COMPONENT" \
                          --request "$BUILD_NUMBER" --plan "$WORKSPACE/requests/$BUILD_NUMBER/release-plan.json"
                    '''
                }
                script {
                    env.RELEASE_APPROVAL_TEXT = readFile("requests/${env.BUILD_NUMBER}/release-plan.txt")
                    env.RELEASE_PLAN_SHA = sh(
                        script: 'sha256sum "requests/$BUILD_NUMBER/release-plan.json"',
                        returnStdout: true).trim().split(' ')[0]
                }
                stash(name: 'approved-release-plan', includes: "requests/${env.BUILD_NUMBER}/release-plan.*")
                archiveArtifacts(artifacts: "requests/${env.BUILD_NUMBER}/release-plan.*")
            }
        }
        stage('Approve Docker Hub publication') {
            options { timeout(time: 15, unit: 'MINUTES') }
            steps {
                input(message: env.RELEASE_APPROVAL_TEXT, ok: 'Publish tested image')
            }
        }
        stage('Publish and verify registry image') {
            agent { label 'piper-wsl22' }
            steps {
                unstash 'approved-release-plan'
                withCredentials([usernamePassword(credentialsId: 'dockerhub-cooper992',
                    usernameVariable: 'DOCKERHUB_USER', passwordVariable: 'DOCKERHUB_TOKEN')]) {
                    withEnv(['PIPER_RELEASE_APPROVED=yes']) {
                        sh '''
                            set +x
                            set -eu
                            python3 /home/cooper/piper-tictactoe-ci/tools/release_image.py publish \
                              --plan "$WORKSPACE/requests/$BUILD_NUMBER/release-plan.json" \
                              --expected-hash "$RELEASE_PLAN_SHA"
                        '''
                    }
                }
            }
            post {
                always {
                    archiveArtifacts(artifacts: "requests/${env.BUILD_NUMBER}/publication.json", allowEmptyArchive: true)
                }
            }
        }
        stage('Synchronize deployment docs') {
            agent { label 'piper-wsl22' }
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-cooper992',
                    usernameVariable: 'DOCKERHUB_USER', passwordVariable: 'DOCKERHUB_TOKEN')]) {
                    sh '''
                        set +x
                        set -eu
                        python3 /home/cooper/piper-tictactoe-ci/tools/sync_release_docs.py \
                          --plan "$WORKSPACE/requests/$BUILD_NUMBER/release-plan.json" \
                          --expected-hash "$RELEASE_PLAN_SHA"
                    '''
                }
            }
            post {
                always {
                    archiveArtifacts(artifacts: "requests/${env.BUILD_NUMBER}/docs-sync.json", allowEmptyArchive: true)
                }
            }
        }
    }
    post {
        always {
            script {
                node('piper-wsl22') {
                    sh '''
                        set -eu
                        python3 /home/cooper/piper-tictactoe-ci/tools/release_image.py cleanup \
                          --plan "$WORKSPACE/requests/$BUILD_NUMBER/release-plan.json"
                    '''
                }
            }
        }
    }
}
