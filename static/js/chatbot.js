document.addEventListener('DOMContentLoaded', () => {
    const chatForm = document.getElementById('chat-form');
    const chatInput = document.getElementById('chat-input');
    const messagesContainer = document.getElementById('chat-messages-container');
    const typingIndicator = document.getElementById('typing-indicator');

    // Attachment Menu
    const attachBtn = document.getElementById('attach-btn');
    const attachmentMenu = document.getElementById('attachment-menu');

    if (attachBtn && attachmentMenu) {
        attachBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            attachmentMenu.classList.toggle('show');
        });

        document.addEventListener('click', (e) => {
            if (!attachmentMenu.contains(e.target) && !attachBtn.contains(e.target)) {
                attachmentMenu.classList.remove('show');
            }
        });
    }

    // Welcome Message Logic
    const welcomeContainer = document.getElementById('welcome-container');
    const welcomeMessageElement = document.getElementById('welcome-message');

    const welcomeMessages = [
        "Halo! Ada yang bisa saya bantu hari ini?",
        "Selamat datang 👋 Apa yang ingin Anda tanyakan?",
        "Hai! Silakan sampaikan kebutuhan Anda.",
        "Butuh bantuan? Saya siap membantu Anda.",
        "Halo! Apa yang bisa saya bantu untuk Anda?",
        "Selamat datang! Ada hal yang ingin Anda cari atau tanyakan?",
        "Hai 👋 Saya di sini untuk membantu. Ada yang bisa saya lakukan?",
        "Butuh informasi atau bantuan tertentu? Silakan beri tahu saya.",
        "Halo! Jangan ragu untuk bertanya, saya siap membantu.",
        "Selamat datang 😊 Apa yang ingin Anda lakukan hari ini?"
    ];

    if (welcomeMessageElement) {
        const randomMessage = welcomeMessages[Math.floor(Math.random() * welcomeMessages.length)];
        welcomeMessageElement.textContent = randomMessage;
    }

    // Auto-resize textarea
    chatInput.addEventListener('input', () => {
        chatInput.style.height = 'auto';
        chatInput.style.height = (chatInput.scrollHeight) + 'px';
    });

    // Handle Enter to send
    chatInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            chatForm.dispatchEvent(new Event('submit', { 'bubbles': true, 'cancelable': true }));
        }
    });

    chatForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const userMessage = chatInput.value.trim();

        if (userMessage) {
            appendMessage(userMessage, 'user');
            chatInput.value = '';
            chatInput.style.height = 'auto'; // Reset height
            sendToAI(userMessage);
        }
    });

    function appendMessage(content, sender, isHtml = false) {
        if (welcomeContainer && welcomeContainer.style.display !== 'none') {
            welcomeContainer.style.display = 'none';
        }

        const isUser = sender === 'user';
        const messageWrapper = document.createElement('div');
        messageWrapper.className = `chat-message chat-message--${sender}`;

        let avatarHTML;
        if (isUser) {
            // Use the avatar URL passed from the template
            const avatarUrl = window.currentUserAvatar || 'https://ui-avatars.com/api/?background=FDB5CE&name=U';
            avatarHTML = `
                <div class="message-avatar" style="background: transparent; border: none; padding: 0;">
                    <img src="${avatarUrl}" alt="User" style="width: 100%; height: 100%; object-fit: cover; border-radius: 50%;">
                </div>
            `;
        } else {
            avatarHTML = `
                <div class="message-avatar" style="background: transparent; border: none; padding: 0;">
                    <img src="/static/icons/icon-48.webp" alt="Zify" style="width: 100%; height: 100%; object-fit: contain;">
                </div>
            `;
        }

        let messageBubbleHTML;
        let actionsHTML = '';

        // --- Action Buttons ---
        // Copy Button (All messages)
        actionsHTML += `<button class="action-btn copy-btn" title="Copy"><i class="fa-regular fa-copy"></i></button>`;

        // Edit Button (User only)
        if (isUser) {
            actionsHTML += `<button class="action-btn edit-btn" title="Edit"><i class="fa-regular fa-pen-to-square"></i></button>`;
        }

        // Delete Button (All messages)
        actionsHTML += `<button class="action-btn delete-btn" title="Hapus"><i class="fa-regular fa-trash-can"></i></button>`;

        const actionsContainer = `<div class="message-actions">${actionsHTML}</div>`;

        if (isHtml) {
            messageBubbleHTML = `
                <div class="message-content">
                    <div class="message-bubble markdown-body">${content}</div>
                    ${actionsContainer}
                </div>
            `;
        } else {
            // For user messages, simple text escape is safer if not using markdown
            const escapedText = document.createElement('div');
            escapedText.innerText = content;
            messageBubbleHTML = `
                <div class="message-content">
                    <div class="message-bubble">${escapedText.innerHTML}</div>
                    ${actionsContainer}
                </div>
            `;
        }

        if (isUser) {
            messageWrapper.innerHTML = messageBubbleHTML + avatarHTML;
        } else {
            messageWrapper.innerHTML = avatarHTML + messageBubbleHTML;
        }

        // --- Event Listeners for Actions ---
        const bubble = messageWrapper.querySelector('.message-bubble');

        // Copy
        const copyBtn = messageWrapper.querySelector('.copy-btn');
        if (copyBtn) {
            copyBtn.addEventListener('click', () => {
                const textToCopy = bubble.innerText;
                navigator.clipboard.writeText(textToCopy).then(() => {
                    // Optional: Visual feedback
                    const originalIcon = copyBtn.innerHTML;
                    copyBtn.innerHTML = '<i class="fa-solid fa-check"></i>';
                    setTimeout(() => copyBtn.innerHTML = originalIcon, 1500);
                });
            });
        }

        // Delete
        const deleteBtn = messageWrapper.querySelector('.delete-btn');
        if (deleteBtn) {
            deleteBtn.addEventListener('click', () => {
                if (confirm('Hapus pesan ini?')) {
                    messageWrapper.remove();
                }
            });
        }

        // Edit (User only)
        const editBtn = messageWrapper.querySelector('.edit-btn');
        if (editBtn) {
            editBtn.addEventListener('click', () => {
                const currentText = bubble.innerText;
                const newText = prompt("Edit pesan Anda:", currentText);
                if (newText !== null && newText.trim() !== "") {
                    bubble.innerText = newText;

                    // Check if next sibling is a bot message (not typing indicator)
                    const nextMessage = messageWrapper.nextElementSibling;
                    if (nextMessage && nextMessage.classList.contains('chat-message--bot') && nextMessage.id !== 'typing-indicator') {
                        nextMessage.remove(); // Remove old AI response
                        sendToAI(newText);    // Regenerate response
                    }
                }
            });
        }

        messagesContainer.insertBefore(messageWrapper, typingIndicator);
        scrollToBottom();
    }

    function showTypingIndicator() {
        typingIndicator.style.display = 'flex';
        scrollToBottom();
    }

    function hideTypingIndicator() {
        typingIndicator.style.display = 'none';
    }

    function scrollToBottom() {
        // Use requestAnimationFrame to ensure DOM is updated
        requestAnimationFrame(() => {
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        });
    }

    async function sendToAI(userMessage) {
        showTypingIndicator();

        try {
            const response = await fetch('/chat/send', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ message: userMessage }),
            });

            if (!response.ok) {
                throw new Error(`Server error: ${response.status}`);
            }

            const data = await response.json();
            hideTypingIndicator();

            if (data.response) {
                // Parse markdown and sanitize
                const rawHtml = marked.parse(data.response);
                const safeHtml = DOMPurify.sanitize(rawHtml);
                appendMessage(safeHtml, 'bot', true);
            } else if (data.error) {
                appendMessage(`Error: ${data.error}`, 'bot');
            }

        } catch (error) {
            console.error('Error:', error);
            hideTypingIndicator();
            appendMessage("Maaf, saya tidak dapat terhubung ke server saat ini.", 'bot');
        }
    }
});