// Rail Language Extension for VS Code
// Provides syntax highlighting and LSP client connection

const vscode = require('vscode');
const path = require('path');
const fs = require('fs');
const { LanguageClient, TransportKind } = require('vscode-languageclient/node');

let client;

function activate(context) {
    const config = vscode.workspace.getConfiguration('rail');

    // Try to find the LSP server. Priority:
    // 1. Explicit rail.lspPath setting
    // 2. Python LSP server relative to the workspace or the extension (tools/lsp_server.py)
    // Otherwise no server is started and the user is asked to set rail.lspPath.
    let serverOptions;

    const explicitLspPath = config.get('lspPath', '');
    if (explicitLspPath && fs.existsSync(explicitLspPath)) {
        // Explicit path to LSP server script
        serverOptions = {
            command: 'python3',
            args: [explicitLspPath],
            transport: TransportKind.stdio
        };
    } else {
        // Try to find lsp_server.py relative to the workspace or extension
        const workspaceFolders = vscode.workspace.workspaceFolders;
        let lspScript = null;

        // Check workspace root (for when editing rail itself)
        if (workspaceFolders) {
            for (const folder of workspaceFolders) {
                const candidate = path.join(folder.uri.fsPath, 'tools', 'lsp_server.py');
                if (fs.existsSync(candidate)) {
                    lspScript = candidate;
                    break;
                }
            }
        }

        // Check relative to extension install path
        if (!lspScript) {
            const extRelative = path.join(context.extensionPath, '..', '..', 'tools', 'lsp_server.py');
            if (fs.existsSync(extRelative)) {
                lspScript = extRelative;
            }
        }

        if (lspScript) {
            serverOptions = {
                command: 'python3',
                args: [lspScript],
                transport: TransportKind.stdio
            };
        } else {
            vscode.window.showErrorMessage(
                'Rail: no language server found. Set "rail.lspPath" to the path of ' +
                'tools/lsp_server.py in a Rail checkout (it runs the rail_native beside it). ' +
                'Syntax highlighting works without it.'
            );
            return;
        }
    }

    const clientOptions = {
        documentSelector: [{ scheme: 'file', language: 'rail' }],
    };

    client = new LanguageClient(
        'rail-lsp',
        'Rail Language Server',
        serverOptions,
        clientOptions
    );

    client.start();

    // Show which server is being used
    const cmd = serverOptions.command;
    const args = serverOptions.args.join(' ');
    vscode.window.setStatusBarMessage(`Rail LSP: ${cmd} ${args}`, 5000);
}

function deactivate() {
    if (client) {
        return client.stop();
    }
}

module.exports = { activate, deactivate };
