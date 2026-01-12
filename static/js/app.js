let selectedFiles = [];

const uploadArea = document.getElementById('upload-area');
const fileInput = document.getElementById('file-input');
const selectedFilesContainer = document.getElementById('selected-files');
const uploadBtn = document.getElementById('upload-btn');
const uploadProgress = document.getElementById('upload-progress');
const progressFill = document.getElementById('progress-fill');
const progressText = document.getElementById('progress-text');
const statusFilter = document.getElementById('status-filter');
const refreshBtn = document.getElementById('refresh-btn');
const resultsList = document.getElementById('results-list');
const detailModal = document.getElementById('detail-modal');
const modalClose = document.getElementById('modal-close');
const modalFilename = document.getElementById('modal-filename');
const modalBody = document.getElementById('modal-body');

async function loadStats() {
    try {
        const response = await fetch('/api/training/stats');
        const data = await response.json();
        document.getElementById('stat-total').textContent = data.total_documents || 0;
        document.getElementById('stat-completed').textContent = data.status_breakdown?.completed || 0;
        document.getElementById('stat-processing').textContent = data.status_breakdown?.processing || 0;
        document.getElementById('stat-pending').textContent = data.status_breakdown?.pending || 0;
        document.getElementById('stat-failed').textContent = data.status_breakdown?.failed || 0;
    } catch (error) { console.error('Error loading stats:', error); }
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024, sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function getFileIcon(filename) {
    const ext = filename.split('.').pop().toLowerCase();
    switch (ext) {
        case 'pdf': return '📕';
        case 'doc': case 'docx': return '📘';
        default: return '📄';
    }
}

function updateSelectedFiles() {
    selectedFilesContainer.innerHTML = '';
    selectedFiles.forEach((file, index) => {
        const fileEl = document.createElement('div');
        fileEl.className = 'selected-file';
        fileEl.innerHTML = `
            <span class="file-name">${getFileIcon(file.name)} ${file.name}</span>
            <span class="file-size">${formatFileSize(file.size)}</span>
            <button class="remove-file" data-index="${index}">&times;</button>
        `;
        selectedFilesContainer.appendChild(fileEl);
    });
    uploadBtn.disabled = selectedFiles.length === 0;
}

function handleFiles(files) {
    const validExtensions = ['.pdf', '.docx', '.doc', '.txt'];
    Array.from(files).forEach(file => {
        const ext = '.' + file.name.split('.').pop().toLowerCase();
        if (validExtensions.includes(ext) && !selectedFiles.some(f => f.name === file.name && f.size === file.size)) {
            selectedFiles.push(file);
        }
    });
    updateSelectedFiles();
}

uploadArea.addEventListener('dragover', (e) => { e.preventDefault(); uploadArea.classList.add('dragover'); });
uploadArea.addEventListener('dragleave', () => { uploadArea.classList.remove('dragover'); });
uploadArea.addEventListener('drop', (e) => { e.preventDefault(); uploadArea.classList.remove('dragover'); handleFiles(e.dataTransfer.files); });
uploadArea.addEventListener('click', () => { fileInput.click(); });
fileInput.addEventListener('change', (e) => { handleFiles(e.target.files); fileInput.value = ''; });
selectedFilesContainer.addEventListener('click', (e) => {
    if (e.target.classList.contains('remove-file')) {
        selectedFiles.splice(parseInt(e.target.dataset.index), 1);
        updateSelectedFiles();
    }
});

uploadBtn.addEventListener('click', async () => {
    if (selectedFiles.length === 0) return;
    uploadBtn.disabled = true;
    uploadProgress.hidden = false;
    progressFill.style.width = '0%';
    progressText.textContent = 'Uploading...';

    const formData = new FormData();
    selectedFiles.forEach(file => formData.append('files', file));

    try {
        progressFill.style.width = '30%';
        const response = await fetch('/api/training/upload', { method: 'POST', body: formData });
        progressFill.style.width = '100%';
        const data = await response.json();

        if (response.ok) {
            progressText.textContent = `Uploaded ${data.total_uploaded} documents. Processing started.`;
            selectedFiles = [];
            updateSelectedFiles();
            setTimeout(() => { uploadProgress.hidden = true; loadStats(); loadDocuments(); }, 2000);
        } else {
            progressText.textContent = `Error: ${data.error || 'Upload failed'}`;
            progressFill.style.background = '#ef4444';
        }
    } catch (error) {
        progressText.textContent = 'Error uploading files';
        progressFill.style.background = '#ef4444';
    }
    uploadBtn.disabled = false;
});

async function loadDocuments() {
    const status = statusFilter.value;
    const url = status ? `/api/training/extractions?status=${status}` : '/api/training/extractions';
    resultsList.innerHTML = '<p class="loading-text">Loading documents...</p>';

    try {
        const response = await fetch(url);
        const data = await response.json();

        if (data.documents && data.documents.length > 0) {
            resultsList.innerHTML = '';
            data.documents.forEach(doc => {
                const card = document.createElement('div');
                card.className = 'document-card';
                card.dataset.id = doc.id;
                const docType = doc.extraction?.document_type || '-';
                const confidence = doc.extraction?.confidence;
                card.innerHTML = `
                    <span class="document-icon">${getFileIcon(doc.filename)}</span>
                    <div class="document-info">
                        <div class="document-name">${doc.filename}</div>
                        <div class="document-meta">${formatFileSize(doc.file_size)} &middot; ${new Date(doc.created_at).toLocaleDateString()}</div>
                    </div>
                    <span class="document-status status-${doc.status}">${doc.status}</span>
                    ${docType !== '-' ? `<span class="document-type">${docType}</span>` : ''}
                    ${confidence !== undefined ? `<span class="document-type">${Math.round(confidence * 100)}%</span>` : ''}
                `;
                card.addEventListener('click', () => showDocumentDetail(doc.id));
                resultsList.appendChild(card);
            });
        } else {
            resultsList.innerHTML = '<p class="no-results">No documents found</p>';
        }
    } catch (error) {
        resultsList.innerHTML = '<p class="no-results">Error loading documents</p>';
    }
}

statusFilter.addEventListener('change', loadDocuments);
refreshBtn.addEventListener('click', () => { loadStats(); loadDocuments(); });

async function showDocumentDetail(documentId) {
    try {
        const response = await fetch(`/api/training/extractions/${documentId}`);
        const data = await response.json();
        if (!response.ok) { alert('Error loading document details'); return; }

        const doc = data.document, ext = data.extraction;
        modalFilename.textContent = doc.filename;

        let confidenceClass = '';
        if (ext?.confidence !== undefined) {
            confidenceClass = ext.confidence >= 0.7 ? '' : ext.confidence >= 0.5 ? 'medium' : 'low';
        }

        modalBody.innerHTML = `
            <div class="detail-section">
                <h4>Document Info</h4>
                <div class="detail-grid">
                    <div class="detail-item"><span class="label">File Type</span><span class="value">${doc.file_type.toUpperCase()}</span></div>
                    <div class="detail-item"><span class="label">File Size</span><span class="value">${formatFileSize(doc.file_size)}</span></div>
                    <div class="detail-item"><span class="label">Status</span><span class="value">${doc.status}</span></div>
                    <div class="detail-item"><span class="label">Uploaded</span><span class="value">${new Date(doc.created_at).toLocaleString()}</span></div>
                    ${doc.processed_at ? `<div class="detail-item"><span class="label">Processed</span><span class="value">${new Date(doc.processed_at).toLocaleString()}</span></div>` : ''}
                </div>
            </div>
            ${ext ? `
            <div class="detail-section">
                <h4>Extraction Results</h4>
                <div class="detail-grid">
                    <div class="detail-item"><span class="label">Document Type</span><span class="value">${ext.document_type || '-'}</span></div>
                    <div class="detail-item">
                        <span class="label">Confidence</span><span class="value">${ext.confidence !== undefined ? Math.round(ext.confidence * 100) + '%' : '-'}</span>
                        ${ext.confidence !== undefined ? `<div class="confidence-bar"><div class="confidence-fill ${confidenceClass}" style="width: ${ext.confidence * 100}%"></div></div>` : ''}
                    </div>
                    <div class="detail-item"><span class="label">Processing Time</span><span class="value">${ext.processing_time_ms ? ext.processing_time_ms + 'ms' : '-'}</span></div>
                </div>
                ${ext.error_message ? `<div class="detail-item" style="margin-top: 1rem; background: #fee2e2;"><span class="label">Error</span><span class="value" style="color: #ef4444;">${ext.error_message}</span></div>` : ''}
            </div>
            ${ext.extracted_data && Object.keys(ext.extracted_data).length > 0 ? `<div class="detail-section"><h4>Extracted Data</h4><pre class="extracted-data">${JSON.stringify(ext.extracted_data, null, 2)}</pre></div>` : ''}
            ` : `<div class="detail-section"><p class="no-results">No extraction data available yet</p></div>`}
        `;
        detailModal.hidden = false;
    } catch (error) { alert('Error loading document details'); }
}

modalClose.addEventListener('click', () => { detailModal.hidden = true; });
detailModal.addEventListener('click', (e) => { if (e.target === detailModal) detailModal.hidden = true; });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !detailModal.hidden) detailModal.hidden = true; });

setInterval(() => { loadStats(); }, 30000);

document.addEventListener('DOMContentLoaded', () => { loadStats(); loadDocuments(); });
