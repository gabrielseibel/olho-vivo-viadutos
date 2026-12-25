ï»¿async function validarReCaptcha() {
	
    try {
        const dominio = window.location.hostname;
        if (dominio.includes("govbr.cloud")) {
            // Verificar se deve ser validado com o reCAPTCHA
            if ($("#hndAcao").val() == "4" && $("#hndItem").val() == "5") {
                const token = await grecaptcha.execute('6LczeRIrAAAAAJXtxaJUVlPrB1hUN5N9tPLkwqNx', { action: 'submit' });
                await this.validaReCaptcha(token);
            }
        }
		
		document.getElementById("confirma").click();
		
    } catch (error) {
        console.log("Error: " + error);
    } 
}

async function validaReCaptcha(token) {
	
    await $.ajax({
            type: "POST",
            url: "recaptcha.asp",
            data: { token: token },
            dataType: "text",
            async: false,
            success: function (response) {
                //  resolve(response);  // Resolve a Promise com os dados recebidos

                console.log("Resposta do servidor: " + String(response).trim());

                if (String(response).trim() === "validado") {
                    enviaDadosAnalytics();
                } else {
                    console.log("Falha na validaÃ§Ã£o do reCAPTCHA.");
                }
            },
            error: function (error) {
                console.error("Erro na requisiÃ§Ã£o AJAX: " + error);
                }
        });
}