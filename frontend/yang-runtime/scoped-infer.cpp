#include "llama.h"
#include <cstdio>
#include <string>
#include <memory>
#include <vector>
#include <algorithm>

// stdin only; never print the prompt or model diagnostics.
int main(int argc,char** argv) {
    if(argc!=2) return 2;
    std::string prompt;
    for(int ch=0;(ch=std::getc(stdin))!=EOF;){
        if(prompt.size()>=2500) return 2;
        prompt.push_back(static_cast<char>(ch));
    }
    llama_log_set([](ggml_log_level,const char*,void*){},nullptr);
    llama_backend_init();
    auto mparams=llama_model_default_params();
    mparams.n_gpu_layers=0;
    mparams.use_extra_bufts=false;
    std::unique_ptr<llama_model,decltype(&llama_model_free)> model(llama_model_load_from_file(argv[1],mparams),llama_model_free);
    if(!model)return 1;
    auto vocab=llama_model_get_vocab(model.get());
    const int n=-llama_tokenize(vocab,prompt.data(),prompt.size(),nullptr,0,true,true);
    if(n<1||n>768)return 2;
    std::vector<llama_token> tokens(n);
    if(llama_tokenize(vocab,prompt.data(),prompt.size(),tokens.data(),n,true,true)!=n)return 1;
    auto cparams=llama_context_default_params();
    cparams.n_ctx=1024; cparams.n_batch=n; cparams.n_ubatch=std::min(n,128);
    cparams.n_threads=2; cparams.n_threads_batch=2;
    std::unique_ptr<llama_context,decltype(&llama_free)> ctx(llama_init_from_model(model.get(),cparams),llama_free);
    if(!ctx)return 1;
    static const char* allowed=R"(root ::= "meal-change" | "meal-observe" | "mouth-water" | "mouth-comfort" | "fullness-food" | "fullness-observe" | "clarify" | "outside")";
    std::unique_ptr<llama_sampler,decltype(&llama_sampler_free)> sampler(llama_sampler_chain_init(llama_sampler_chain_default_params()),llama_sampler_free);
    if(!sampler)return 1;
    llama_sampler* grammar=llama_sampler_init_grammar(vocab,allowed,"root");
    if(!grammar)return 1;
    llama_sampler_chain_add(sampler.get(),grammar);
    llama_sampler_chain_add(sampler.get(),llama_sampler_init_greedy());
    if(llama_decode(ctx.get(),llama_batch_get_one(tokens.data(),n)))return 1;
    std::string response;
    for(int i=0;i<12;i++){
        llama_token token=llama_sampler_sample(sampler.get(),ctx.get(),-1);
        if(llama_vocab_is_eog(vocab,token)){
            std::fwrite(response.data(),1,response.size(),stdout);
            return 0;
        }
        char buf[128];
        const int m=llama_token_to_piece(vocab,token,buf,sizeof(buf),0,false);
        if(m<0||response.size()+m>48)return 1;
        response.append(buf,m);
        if(llama_decode(ctx.get(),llama_batch_get_one(&token,1)))return 1;
    }
    return 1;
}
